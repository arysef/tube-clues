FROM python:3.11-slim

WORKDIR /app
RUN useradd --create-home --user-group --uid 10001 tubeclues && command -v setpriv
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY entrypoint.sh streamlit.py helpers.py video_processing.py prompts.py gemini_backend.py transcripts.py sift_prompt.txt ./
COPY data/magnifying-glass.png data/
COPY static/amigo.png static/
COPY .streamlit/config.toml .streamlit/

ENV HOST=0.0.0.0 PORT=8501 TUBECLUES_CACHE_DIR=/data/gemini \
    HOME=/home/tubeclues PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8501
# Fly mounts a root-owned volume. Only the cache directory needs to be writable.
ENTRYPOINT ["/bin/sh", "-ec", "install -d -m 0700 -o tubeclues -g tubeclues /data/gemini && exec setpriv --reuid=tubeclues --regid=tubeclues --init-groups --no-new-privs bash entrypoint.sh"]
