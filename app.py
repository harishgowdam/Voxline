"""Run locally with python app.py, then open http://127.0.0.1:8000."""

import re
from pathlib import Path
from typing import Literal

import uvicorn
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

import cloud

WEB = Path(__file__).resolve().parent / "web"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=cloud.MAX_TEXT)
    language: str = Field(min_length=2, max_length=32)

    @field_validator("text")
    @classmethod
    def clean_text(cls, text):
        if not text.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", text):
            raise ValueError("Enter readable text.")
        return text.strip()


class Speech(Script):
    voice: str = Field(min_length=1, max_length=128)
    engine: Literal["standard", "neural"]
    rate: int = Field(default=100, ge=75, le=150, multiple_of=5)


class Translation(Script):
    source: str = Field(min_length=2, max_length=5)


def problem(message, status):
    return JSONResponse({"detail": message}, status_code=status)


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Keep unrelated websites from spending the local user's AWS credits.
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site" or (
            origin and origin != f"{request.url.scheme}://{request.url.netloc}"):
        return problem("Open the app at its local address.", 403)
    if request.method == "POST":
        if request.headers.get("content-type", "").split(";")[0].lower() != "application/json":
            return problem("Expected JSON.", 415)
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 6 or int(size) > 48000:
            return problem("Request is too large or missing a length.", 413)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; object-src 'none'; "
                                   "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    })
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    return problem("Enter 1–3,000 readable characters and check the language and voice settings.", 422)


@app.exception_handler(cloud.StudioError)
async def studio_error(request, error):
    return problem(str(error), error.status)


@app.exception_handler(BotoCoreError)
@app.exception_handler(ClientError)
async def sdk_error(request, error):
    return await studio_error(request, cloud.aws_problem(error))


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/app.js")
def javascript():
    return FileResponse(WEB / "app.js", media_type="text/javascript")


@app.get("/style.css")
def stylesheet():
    return FileResponse(WEB / "style.css", media_type="text/css")


@app.get("/api/voices")
def voices():
    return cloud.catalog()


@app.post("/api/speech")
def speech(data: Speech):
    audio = cloud.speak(**data.model_dump())
    return Response(audio, media_type="audio/mpeg",
                    headers={"Content-Disposition": 'inline; filename="voxline.mp3"'})


@app.post("/api/translate")
def translation(data: Translation):
    return {"text": cloud.translate(**data.model_dump())}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False, access_log=False)
