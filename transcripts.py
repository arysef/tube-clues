"""Retrieve manual English captions or transcribe the YouTube URL with Hydrogen."""

import logging
from string import printable

from youtube_transcript_api import YouTubeTranscriptApi

from gemini_backend import WEEK, cache, complete


TRANSCRIBE = "Transcribe the spoken audio verbatim in its original language. Return only the transcript."


def get_cached_transcript(video_id: str, *, wait_for_pending: bool = True):
    # Upstream reuses generated audio first, then manual captions, before starting any work.
    audio = complete(TRANSCRIBE, "", video_id, cached_only=True, wait_for_pending=wait_for_pending)
    if audio:
        return audio, False
    captions = cache.get(("manual-captions", video_id))
    if captions:
        return captions, True
    return None


def get_transcript(video_id: str, task_type: str):
    if task_type == "audio":
        return complete(TRANSCRIBE, "", video_id, ttl=WEEK)
    if task_type != "youtube":
        raise ValueError(f"Unknown transcript type: {task_type}")

    key = ("manual-captions", video_id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        track = YouTubeTranscriptApi().list(video_id).find_manually_created_transcript(["en", "en-US"])
        text = " ".join(snippet.text for snippet in track.fetch()).replace("\n", " ")
        text = "".join(ch for ch in text if ch in printable)
    except Exception as error:
        logging.info("YouTube captions unavailable for %s (%s)", video_id, type(error).__name__)
        # Avoid delaying every Streamlit rerun while the audio transcript is in use.
        cache.set(key, "", expire=60)
        return None
    if text:
        cache.set(key, text, expire=WEEK)
    return text
