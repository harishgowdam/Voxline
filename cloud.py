"""Amazon Polly voice discovery, speech synthesis and optional translation."""

import os
import time
from contextlib import closing
from functools import lru_cache
from threading import Lock
from xml.sax.saxutils import escape

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

# A local desktop should not try the EC2 metadata service when signed out.
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
CONFIG = Config(connect_timeout=5, read_timeout=65,
                retries={"mode": "standard", "total_max_attempts": 2})
ENGINES = ("standard", "neural")
MAX_TEXT = 3000
LANGUAGES = {
    "ar": "Arabic", "ca": "Catalan", "zh": "Chinese (Simplified)",
    "cs": "Czech", "da": "Danish", "nl": "Dutch", "en": "English",
    "fi": "Finnish", "fr": "French", "de": "German", "hi": "Hindi",
    "is": "Icelandic", "it": "Italian", "ja": "Japanese", "kn": "Kannada",
    "ko": "Korean", "ml": "Malayalam", "mr": "Marathi", "no": "Norwegian",
    "pl": "Polish", "pt": "Portuguese (Brazil)", "pt-PT": "Portuguese (Portugal)",
    "ro": "Romanian", "ru": "Russian", "es": "Spanish", "es-MX": "Spanish (Mexico)",
    "sv": "Swedish", "ta": "Tamil", "te": "Telugu", "tr": "Turkish", "cy": "Welsh"
}


class StudioError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@lru_cache(maxsize=2)
def client(service):
    session = boto3.Session()
    region = os.getenv("AWS_REGION") or session.region_name or "ap-south-1"
    return session.client(service, region_name=region, config=CONFIG)


def translate_code(locale):
    """Translate and Polly use different identifiers for some languages."""
    special = {"arb": "ar", "cmn-CN": "zh", "nb-NO": "no",
               "es-MX": "es-MX", "pt-PT": "pt-PT"}
    code = special.get(locale, locale.split("-")[0])
    return code if code in LANGUAGES else None


def list_voices(polly):
    # Include secondary languages, e.g. the same Aditi voice works in Hindi
    # and Indian English. Only expose public standard and neural voices.
    rows = {}
    params = {"IncludeAdditionalLanguageCodes": True}
    while True:
        page = polly.describe_voices(**params)
        for voice in page.get("Voices", []):
            if voice.get("Origin", "aws") != "aws" or voice.get("Status", "active") != "active":
                continue
            engines = [e for e in ENGINES if e in voice.get("SupportedEngines", [])]
            if not engines:
                continue
            for lang in [voice["LanguageCode"], *voice.get("AdditionalLanguageCodes", [])]:
                key = (lang, voice["Id"])
                rows[key] = {
                    "language": lang, "id": voice["Id"], "name": voice.get("Name") or voice["Id"],
                    "gender": voice.get("Gender", ""), "engines": engines,
                    "target": translate_code(lang)
                }
        token = page.get("NextToken")
        if not token:
            break
        params["NextToken"] = token
    if not rows:
        raise StudioError("No Standard or Neural voices found. Check your AWS region.", 503)
    return [rows[key] for key in sorted(rows)]


_lock = Lock()
_catalog = None
_expires = 0.0


def catalog():
    """Cache only voice metadata for 15 minutes, never text or audio."""
    global _catalog, _expires
    with _lock:
        if not _catalog or time.monotonic() >= _expires:
            polly = client("polly")
            _catalog = {"voices": list_voices(polly), "region": polly.meta.region_name,
                        "sources": LANGUAGES}
            _expires = time.monotonic() + 900
        return _catalog


def speak(text, voice, language, engine, rate):
    if not any(row["id"] == voice and row["language"] == language and engine in row["engines"]
               for row in catalog()["voices"]):
        raise StudioError("That voice, language and engine do not match. Reload the voice list.")
    kind = "text"
    if rate != 100:
        # Construct our own SSML and treat any pasted tags as literal text.
        text = f'<speak><prosody rate="{rate}%">{escape(text)}</prosody></speak>'
        if len(text) > 6000:
            raise StudioError("Too much markup after escaping special characters. Shorten the script or use 1× speed.")
        kind = "ssml"
    result = client("polly").synthesize_speech(
        VoiceId=voice, LanguageCode=language, Engine=engine,
        Text=text, TextType=kind, OutputFormat="mp3"
    )
    with closing(result["AudioStream"]) as stream:
        audio = stream.read()
    if not audio:
        raise StudioError("Polly returned no audio. Try another voice or script.", 502)
    return audio


def translate(text, source, language):
    target = translate_code(language)
    if not target or source not in LANGUAGES or not any(
            row["language"] == language for row in catalog()["voices"]):
        raise StudioError("Choose a supported source language and speech language.")
    if source.split("-")[0] == target.split("-")[0]:
        raise StudioError("Choose two different languages for translation.")
    if len(text.encode("utf-8")) > 10000:
        raise StudioError("Translation accepts at most 10,000 UTF-8 bytes. Shorten the script.")
    result = client("translate").translate_text(
        Text=text, SourceLanguageCode=source, TargetLanguageCode=target
    )
    return result["TranslatedText"]


def aws_problem(error):
    """Keep raw SDK exceptions, account IDs and input text out of HTTP responses."""
    if isinstance(error, ClientError):
        code = error.response["Error"]["Code"]
        operation = error.operation_name
        if code in {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation"}:
            service = "translate" if operation == "TranslateText" else "polly"
            return StudioError(f"AWS denied {service}:{operation}. Check the IAM permissions for your profile.", 403)
        if code in {"Throttling", "ThrottlingException", "TooManyRequestsException"}:
            return StudioError("AWS is busy. Wait a moment before trying again.", 429)
        if code in {"ExpiredToken", "ExpiredTokenException", "UnrecognizedClientException",
                    "InvalidClientTokenId", "InvalidSignatureException"}:
            return StudioError("Your AWS session is invalid or expired. Sign in again and restart the app.", 503)
        if code in {"InvalidSsmlException", "TextLengthExceededException", "TextSizeLimitExceededException",
                    "InvalidParameterValueException", "LanguageNotSupportedException", "ValidationException",
                    "UnsupportedLanguagePairException", "EngineNotSupportedException"}:
            return StudioError(f"AWS rejected this request ({code}). Check the text, language and voice settings.")
        return StudioError("AWS could not complete the request. Check the region and try again.", 502)
    if isinstance(error, BotoCoreError) and type(error).__name__ in {
        "EndpointConnectionError", "ConnectionClosedError", "ConnectTimeoutError", "ReadTimeoutError",
        "ProxyConnectionError", "SSLError"
    }:
        return StudioError("Could not reach AWS. Check your connection and configured region.", 503)
    return StudioError("Check your AWS profile and sign in again. Restart the server after changing profiles.", 503)
