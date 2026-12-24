"""Gemini transport and local replacements for the shared response cache."""

import hashlib
import json
import os
from contextlib import nullcontext
from pathlib import Path

from diskcache import Cache
from dotenv import dotenv_values
from filelock import FileLock
from google import genai
from google.genai import errors, types

from helpers import to_video_url


ROOT = Path(__file__).resolve().parent
cache_dir = os.getenv("TUBECLUES_CACHE_DIR")
# Leave headroom for SQLite, its journal and lock files on the 1 GB disk.
cache = (Cache(cache_dir, size_limit=750_000_000) if cache_dir
         else Cache(str(ROOT / "cached_transcripts" / "gemini")))
WEEK = 7 * 24 * 60 * 60
MONTH = 30 * 24 * 60 * 60


def stream(instruction, text, video_id=None, *, json_output=False, search=False, ttl=MONTH,
           cached_only=False, wait_for_pending=True):
    """Yield cumulative text, just as the upstream streaming UI expects."""
    config = dotenv_values(ROOT / ".env", interpolate=False)
    model = os.getenv("GEMINI_MODEL") or config.get("GEMINI_MODEL") or "gemini-4-hydrogen"
    # Hydrogen counts thinking toward the upstream report's 8,000-token budget.
    max_tokens = 8000 if search else None
    thinking = types.ThinkingConfig(thinking_level="LOW") if search else None
    identity = [model, instruction, text, video_id, json_output, search, max_tokens]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    # Serialize matching requests across sessions. Cache only completed responses.
    lock = FileLock(str(Path(cache.directory) / (key + ".lock")))
    with nullcontext() if cached_only and not wait_for_pending else lock:
        saved = cache.get(key)
        if saved is not None:
            yield saved
            return
        if cached_only:
            return

        api_key = os.getenv("GEMINI_API_KEY") or config.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("Set GEMINI_API_KEY in the environment or local .env file.")
        parts = []
        if video_id is not None:
            parts.append(types.Part.from_uri(file_uri=to_video_url(video_id), mime_type="video/mp4"))
        if text:
            parts.append(types.Part.from_text(text=text))
        settings = types.GenerateContentConfig(
            system_instruction=instruction,
            response_mime_type="application/json" if json_output else None,
            tools=[types.Tool(google_search=types.GoogleSearch())] if search else None,
            max_output_tokens=max_tokens,
            thinking_config=thinking,
        )
        total = ""
        try:
            with genai.Client(api_key=api_key, vertexai=False, http_options=types.HttpOptions(timeout=180_000)) as client:
                for chunk in client.models.generate_content_stream(model=model, contents=parts, config=settings):
                    if chunk.candidates:
                        reason = chunk.candidates[0].finish_reason
                        report_at_limit = search and reason == types.FinishReason.MAX_TOKENS
                        if reason and reason != types.FinishReason.STOP and not report_at_limit:
                            raise RuntimeError(f"Gemini did not complete the response ({reason.value}).")
                    if chunk.text:
                        total += chunk.text
                        yield total
        except errors.APIError as exc:
            raise RuntimeError(f"Gemini request failed (HTTP {exc.code}).") from None
        if not total.strip():
            raise RuntimeError("Gemini returned no text.")
        cache.set(key, total, expire=ttl)


def complete(instruction, text, video_id=None, **options):
    answer = ""
    for answer in stream(instruction, text, video_id, **options):
        pass
    return answer
