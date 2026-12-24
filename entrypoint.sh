#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [[ -x .venv/bin/python ]]; then
    export PATH="$PWD/.venv/bin:$PATH"
fi
if [[ -n "${RENDER:-}" ]]; then
    : "${TUBECLUES_PASSWORD:?Set the Tube Clues access password on Render}"
    : "${GEMINI_API_KEY:?Set the Gemini API key on Render}"
    export HOST=0.0.0.0
    export STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=false
    export STREAMLIT_SERVER_FILE_WATCHER_TYPE=none
fi
exec python -I -m streamlit run streamlit.py \
    --server.headless=true --browser.gatherUsageStats=false \
    --server.address="${HOST:-127.0.0.1}" --server.port="${PORT:-8501}"
