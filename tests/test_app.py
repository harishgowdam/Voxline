"""Offline integration tests. Botocore validates the expected request shapes."""
import io
import unittest
from unittest.mock import patch

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import NoCredentialsError
from botocore.response import StreamingBody
from botocore.stub import Stubber
from fastapi.testclient import TestClient

import cloud
from app import app

ADITI = {"Id": "Aditi", "Name": "Aditi", "LanguageCode": "en-IN",
         "AdditionalLanguageCodes": ["hi-IN"], "Gender": "Female",
         "SupportedEngines": ["standard"]}
KAJAL = {"Id": "Kajal", "Name": "Kajal", "LanguageCode": "hi-IN",
         "Gender": "Female", "SupportedEngines": ["neural", "generative"]}
SPEECH = {"text": "नमस्ते दुनिया", "language": "hi-IN", "voice": "Aditi",
          "engine": "standard", "rate": 100}
LIST = {"IncludeAdditionalLanguageCodes": True}


class TestStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = TestClient(app, base_url="http://127.0.0.1:8000")
        # Unsigned clients are local to these tests and never make network requests.
        with patch.dict("os.environ", {"AWS_PROFILE": "default"}):
            # A temporary empty config keeps tests independent of local AWS profiles.
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as folder:
                config = Path(folder) / "config"
                config.write_text("[default]\nregion=ap-south-1\n")
                with patch.dict("os.environ", {"AWS_CONFIG_FILE": str(config),
                                               "AWS_SHARED_CREDENTIALS_FILE": str(config)}):
                    session = boto3.Session()
                    cls.clients = {name: session.client(name, region_name="ap-south-1",
                                   config=Config(signature_version=UNSIGNED))
                                   for name in ("polly", "translate")}

    def setUp(self):
        self.mock = patch("cloud.client", side_effect=self.clients.__getitem__)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.polly, self.translator = [Stubber(c) for c in self.clients.values()]
        for stub in (self.polly, self.translator):
            stub.activate()
            self.addCleanup(stub.deactivate)
            self.addCleanup(stub.assert_no_pending_responses)
        cloud._catalog = None
        self.addCleanup(setattr, cloud, "_catalog", None)

    def catalog(self):
        self.polly.add_response("describe_voices", {"Voices": [ADITI, KAJAL]}, LIST)

    def test_local_page(self):
        r = self.web.get("/")
        self.assertIn("Voxline", r.text)
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(self.web.get("/cloud.py").status_code, 404)

    def test_pagination_bilingual_and_cache(self):
        self.polly.add_response("describe_voices", {"Voices":[ADITI], "NextToken":"more"}, LIST)
        custom = dict(ADITI, Id="Custom", Origin="customer")
        self.polly.add_response("describe_voices",
            {"Voices":[KAJAL,ADITI,custom,dict(KAJAL, Id="Other", SupportedEngines=["generative"])]},
            dict(LIST, NextToken="more"))
        r = self.web.get("/api/voices").json()
        self.assertEqual(r["region"], "ap-south-1")
        self.assertEqual([(v["id"], v["language"], v["engines"]) for v in r["voices"]],
                         [("Aditi","en-IN",["standard"]), ("Aditi","hi-IN",["standard"]),
                          ("Kajal","hi-IN",["neural"])])
        self.assertEqual(self.web.get("/api/voices").json(), r)

    def test_explicit_hindi_and_mp3(self):
        self.catalog()
        audio = b"ID3-test"
        stream = io.BytesIO(audio)
        self.polly.add_response("synthesize_speech",
            {"AudioStream":StreamingBody(stream,len(audio)), "ContentType":"audio/mpeg"},
            {"Text":SPEECH["text"], "TextType":"text", "OutputFormat":"mp3", "LanguageCode":"hi-IN",
             "Engine":"standard","VoiceId":"Aditi"})
        r = self.web.post("/api/speech", json=SPEECH)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "audio/mpeg")
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(r.content, audio)
        self.assertTrue(stream.closed)

    def test_speed_escapes_ssml(self):
        self.catalog()
        self.polly.add_response("synthesize_speech", {"AudioStream":io.BytesIO(b"test")},
            {"Text":'<speak><prosody rate="85%">A &amp; B &lt;break/&gt;</prosody></speak>',
             "TextType":"ssml","OutputFormat":"mp3","LanguageCode":"hi-IN","Engine":"neural","VoiceId":"Kajal"})
        r = self.web.post("/api/speech", json=dict(SPEECH,rate=85,text="A & B <break/>",voice="Kajal",engine="neural"))
        self.assertEqual(r.status_code, 200)

    def test_voice_mismatch_and_ssml_limit(self):
        self.catalog()
        for case in [{"voice":"Joanna"}, {"engine":"neural"}, {"language":"ta-IN"},
                     {"rate":90,"text":"&"*2100}]:
            self.assertEqual(self.web.post("/api/speech",json={**SPEECH, **case}).status_code, 400)

    def test_invalid_requests_never_contact_aws(self):
        for change in [{"text":""}, {"text":"  "}, {"text":"x"*3001},{"text":"a\x00b"},
                       {"rate":30}, {"rate":"100"}, {"voice":1}, {"engine":"bad"}, {"other":True}]:
            self.assertEqual(self.web.post("/api/speech",json={**SPEECH, **change}).status_code, 422)

    def test_cross_site_and_non_json_rejected(self):
        for headers in ({"Origin":"https://example.org"}, {"Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.web.post("/api/speech",json=SPEECH,headers=headers).status_code, 403)
        self.assertEqual(self.web.post("/api/speech",data=SPEECH).status_code, 415)
        self.assertEqual(self.web.post("/api/speech",json={"text":"x"*49000}).status_code, 413)
        self.assertEqual(self.web.get("/",headers={"host":"invalid.example"}).status_code, 400)

    def test_translate_tamil_to_english(self):
        self.catalog()
        self.translator.add_response("translate_text",
            {"TranslatedText":"Good morning", "SourceLanguageCode":"ta", "TargetLanguageCode":"en"},
            {"Text":"காலை வணக்கம்", "SourceLanguageCode":"ta","TargetLanguageCode":"en"})
        r = self.web.post("/api/translate",json={"text":"காலை வணக்கம்","language":"en-IN","source":"ta"})
        self.assertEqual(r.json(),{"text":"Good morning"})

    def test_translation_guards(self):
        self.catalog()
        for source, lang, text in [("hi","hi-IN","x"), ("xx","hi-IN","x"),
                                   ("en","ta-IN","x"), ("hi","en-IN","🚆"*2600)]:
            self.assertEqual(self.web.post("/api/translate",json={"text":text,"source":source,
                                                                  "language":lang}).status_code, 400)

    def test_denied_and_throttled(self):
        self.catalog()
        for code, expected in (("AccessDeniedException",403),("ThrottlingException",429)):
            self.polly.add_client_error("synthesize_speech",code,"internal account details")
            r = self.web.post("/api/speech",json=SPEECH)
            self.assertEqual(r.status_code, expected)
            self.assertNotIn("internal account details",r.text)

    def test_signed_out(self):
        with patch("cloud.client",side_effect=NoCredentialsError()):
            r = self.web.get("/api/voices")
            self.assertEqual(r.status_code, 503)
            self.assertIn("AWS profile",r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
