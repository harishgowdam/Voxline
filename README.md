# Voxline · Multilingual text to speech with Amazon Polly

Voxline turns a short script into a downloadable MP3. Pick a language, choose an available voice and speed, and listen before saving. The local Python server uses FastAPI and the AWS SDK for Python (Boto3). The interface uses HTML, CSS and JavaScript.

## Try it before setting up AWS

Open **web/index.html** in Edge or Chrome and press **Play speech**. This uses your browser's speech service. Installed voices vary, and some need internet access. Browser mode has no MP3 export.

**For Amazon Polly** follow the steps below and open the local server address. Opening the HTML file directly always starts the browser-only preview.

## 1. Give your AWS identity access

Use your own AWS account or an approved lab account. A profile with Polly access is enough to start. Skip policy changes if your identity already has the necessary permissions.

- Under **IAM → Policies → Create policy**, switch to JSON, paste the contents of **aws/polly-policy.json**, and save it as **VoxlinePolly**. Attach it to the non-root user or role you use for this project. If your school manages access, give the policy to its administrator.
- This policy grants `polly:DescribeVoices` and `polly:SynthesizeSpeech`. No S3 bucket, database, Lambda function or audio hosting account is required.
- Optional translation uses **aws/optional-translate-policy.json**. Add that permission only if you want the Translate button to work. Source language is explicit, so the app does not call Amazon Comprehend.
- For the console sign-in method below, the identity also needs the AWS managed policy **SignInLocalDevelopmentAccess**. IAM Identity Center users can use the SSO method instead.

Keep credentials out of all project files and out of the web page. Avoid root credentials and long-lived keys. Check [Polly pricing](https://aws.amazon.com/polly/pricing/) and [Translate pricing](https://aws.amazon.com/translate/pricing/) before generating speech or translating. Both can incur charges. For a demo, use short samples and replay the generated MP3 as needed.

## 2. Sign in on Windows

Install [Python 3.11 or newer](https://www.python.org/downloads/) and [AWS CLI v2.32 or newer](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html). Extract the archive, open the **Voxline** folder containing **app.py** in VS Code and open a PowerShell terminal.

For a personal account with an authorized console login, run the following command and complete the AWS sign-in in your browser. If asked for a region, use `ap-south-1` for Mumbai or another region that supports your chosen services.

```powershell
aws login --profile voxline
```

If your organization uses IAM Identity Center, use these commands instead. The first command asks for your organization's SSO URL, SSO region and account details. You only configure the profile once.

```powershell
aws configure sso --profile voxline
aws sso login --profile voxline
```

For either method, select the profile in the terminal where you will run the project. If you already have an authorized named profile, substitute its name. If your lab provides temporary environment credentials, use those as instructed by the lab and skip the profile selection.

```powershell
$env:AWS_PROFILE = "voxline"
aws sts get-caller-identity
```

Verify the account locally. Do not share this command's output publicly. The server reads AWS_REGION first, then the AWS SDK's configured region and finally `ap-south-1`.

## 3. Start the app

**Windows shortcut** — Run the following in the same PowerShell window. The launcher creates a virtual environment and installs the packages on first use. It can also be opened by double-clicking it when using the saved profile named `voxline`.

```powershell
.\Start_Voxline.bat
```

**Manual Windows setup** — You can also run the underlying commands individually. If the `py` launcher is unavailable, use `python` for the first command.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_aws.py
.\.venv\Scripts\python.exe app.py
```

**macOS or Linux** — Use the same AWS sign-in method from step 2. Then run these commands in the extracted folder.

```bash
export AWS_PROFILE=voxline
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python verify_aws.py
.venv/bin/python app.py
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. Keep the terminal running. The app attempts to load the voices in your AWS region. If the connection fails, it stays in Browser mode. Open **Setup guide** to see the issue. Once your credentials work, restart the server and reload the page. Stop the server with **Ctrl+C**.

## 4. Give a one-minute demonstration

1. Make sure the header shows **Amazon Polly**. Select **English (India)**, choose **Aditi** if available and leave the engine at **Standard**. Enter “Good morning. Welcome to our cloud computing project.” Click **Generate speech**.
2. Replay the result using the player. Click **Download MP3**. Replaying or downloading this result does not call Polly again.
3. Click **Try a sample** and select **Hindi (India)**. Alternatively, paste “नमस्ते। हमारे क्लाउड कंप्यूटिंग प्रोजेक्ट में आपका स्वागत है।” Select a Hindi voice, change speed to **0.90×** and generate again. Aditi can read Hindi and Indian English. The app passes the selected language code explicitly.
4. If the optional Translate permission is enabled, paste “காலை வணக்கம்” and click **Translate**. Choose **Tamil** as the source and **English (India)** as the target. Review the result, click **Use translation**, then **Generate speech**. The undo arrow restores the original script.

Changing the voice language changes pronunciation. To change the words to another language, use Translate. For an untouched demo script, selecting a language loads a matching sample when one is available. User-entered text stays intact.

### Language coverage and limits

- The app reads Amazon Polly's live voice catalog and displays public Standard and Neural voices. Only compatible engines are enabled. Some languages and voices depend on the AWS region.
- AWS currently lists Indian English and Hindi. Tamil is available as an Amazon Translate input. For direct Tamil playback, use Browser mode with a Tamil voice installed on your device. No Tamil Polly MP3 is offered unless AWS adds a supported voice.
- One request accepts up to 3,000 Unicode code points. Import supports plain UTF-8 .txt files. Polly limits synchronous audio to 10 minutes, so split a script if a slow reading is cut short.
- At 1.00×, the app sends plain text. For other speeds (0.75× to 1.50×), it escapes the input and wraps it in an SSML prosody element. The resulting SSML must fit 6,000 total characters. Amazon Translate accepts up to 10,000 UTF-8 bytes. Shorten a longer translation before synthesizing.
- The browser keeps only the latest generated MP3 in memory. Download your work before generating another clip or closing the page. The app has no local database or session history. AWS receives text for cloud operations. A browser voice may also use an external speech provider. Use non-sensitive demo text.
- This project runs on the loopback address for individual use. It has no public user authentication or per-user spending controls. Before any public deployment, add authentication, usage limits, HTTPS and an AWS role with least privilege.

## How the project works

| Component | Responsibility |
| --- | --- |
| web/index.html, style.css, app.js | Editor, voice selection, translation review, browser playback and MP3 player |
| app.py | Local FastAPI server, request validation, same-origin checks and audio response |
| cloud.py | AWS SDK clients, 15-minute voice metadata cache, language matching, SSML and translation |
| aws/ | Separate IAM permission policies for the two AWS services |
| verify_aws.py | Account-specific connection check and optional speech test |
| tests/test_app.py | Offline tests with Botocore Stubber and FastAPI TestClient |

The browser asks **GET /api/voices** for compatible options. When you press Generate, **POST /api/speech** validates the request and calls Polly SynthesizeSpeech. The backend reads the audio stream, closes it and returns audio/mpeg to the browser. **POST /api/translate** is separate, so the user can review the translated text first.

A sample speech request body is shown below.

```json
{
  "text": "नमस्ते दुनिया",
  "language": "hi-IN",
  "voice": "Aditi",
  "engine": "standard",
  "rate": 100
}
```

## Test the project

These offline tests use mock AWS responses, require no credentials and make no billable calls.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux substitute `.venv/bin/python` for the Windows interpreter. The tests check voice discovery, pagination, secondary languages, valid synthesis requests, mismatched voice settings, input limits, translation, error handling and cross-site requests.

To verify real AWS access, run **verify_aws.py** with the same Python interpreter and AWS profile. By default it lists voices only. Add **--speak** to send one short, potentially billable Standard English phrase to Polly and save **voxline-check.mp3** in the current folder. Play the result to verify your account's audio output.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Browser mode is selected | Check that the address begins with http://127.0.0.1:8000. Open Setup guide for connection details and run verify_aws.py. |
| AWS sign-in expired | Repeat aws login or aws sso login with your profile, then restart the server. |
| AWS denied an operation | Match the reported action to the required policy. Check that your terminal is using the correct profile. |
| No browser voice plays | Open the downloaded file in Edge or Chrome. Install a speech voice for the language or try Polly mode. |
| A voice or language is missing | Check the region and choose a public Standard or Neural voice. The app filters out incompatible engines. |
| Port 8000 already in use | Stop the previous server with Ctrl+C or change the port at the bottom of app.py and open the matching URL. |

## Interview talking points

**Why use a backend?** It keeps credentials out of JavaScript and validates voice and language settings before spending AWS credits.

**What is SSML?** Speech Synthesis Markup Language tells a speech engine how to read text. Voxline uses the prosody rate attribute to change speed.

**How do multiple languages work?** A voice ID identifies the speaker. The language code identifies the language and regional pronunciation. A bilingual voice can need both values. Translation is a separate operation that changes the written words.

**How could the project support long documents?** A next version could use Polly's asynchronous StartSpeechSynthesisTask operation and a private S3 bucket. The current short-script workflow needs neither.

## AWS references

[Polly voices](https://docs.aws.amazon.com/polly/latest/dg/available-voices.html) ·
[DescribeVoices](https://docs.aws.amazon.com/polly/latest/APIReference/API_DescribeVoices.html) ·
[SynthesizeSpeech](https://docs.aws.amazon.com/polly/latest/APIReference/API_SynthesizeSpeech.html) ·
[Polly quotas](https://docs.aws.amazon.com/polly/latest/dg/limits.html) ·
[Speech rate](https://docs.aws.amazon.com/polly/latest/dg/prosody-tag.html) ·
[TranslateText](https://docs.aws.amazon.com/translate/latest/APIReference/API_TranslateText.html) ·
[Translate languages](https://docs.aws.amazon.com/translate/latest/dg/what-is-languages.html) ·
[AWS CLI console login](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) ·
[SSO setup](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html) ·
[Boto3 credentials](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)
