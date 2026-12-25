"""Optional check of the configured AWS account. No synthesis without --speak."""
import argparse
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

import cloud


def main():
    parser = argparse.ArgumentParser(description="Check your AWS profile and Amazon Polly connection.")
    parser.add_argument("--speak", action="store_true",
                        help="Send one short billable sample to Polly and save voxline-check.mp3.")
    args = parser.parse_args()
    output = Path("voxline-check.mp3")
    if args.speak and output.exists():
        parser.error("Move voxline-check.mp3 to a new name before creating another sample.")
    try:
        catalog = cloud.catalog()
        rows = catalog["voices"]
        print("Connected to Amazon Polly in", catalog["region"])
        print("Available speech locales:", ", ".join(sorted({v["language"] for v in rows})))
        for language in ("en-IN", "hi-IN"):
            print(language, ", ".join(v["name"] for v in rows if v["language"] == language) or "unavailable")
        if args.speak:
            selected = next((v for code in ("en-IN", "en-US", "en-GB") for v in rows
                             if v["language"] == code and "standard" in v["engines"]), None)
            if not selected:
                parser.error("No suitable Standard English voice found. Choose another voice in the app.")
            payload = cloud.speak("Hello from Voxline. Your speech project is ready.",
                                  selected["id"], selected["language"], "standard", 100)
            with output.open("xb") as target:
                target.write(payload)
            print("Saved", len(payload), "bytes to", output)
    except (BotoCoreError, ClientError) as error:
        parser.exit(1, str(cloud.aws_problem(error)) + "\n")
    except cloud.StudioError as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
