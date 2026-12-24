#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [[ -x .venv/bin/python ]]; then
    export PATH="$PWD/.venv/bin:$PATH"
fi
if [[ -n "${FLY_APP_NAME:-}" || -n "${RENDER:-}" ]]; then
    export HOST=0.0.0.0
fi
if [[ "${HOST:-127.0.0.1}" != "127.0.0.1" && "${HOST:-}" != "localhost" && "${HOST:-}" != "::1" ]]; then
    if [[ "${TUBECLUES_PUBLIC:-}" != "1" ]]; then
        : "${TUBECLUES_PASSWORD:?Set an access password or enable public access}"
    fi
    : "${GEMINI_API_KEY:?Set the Gemini API key}"
    export STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none
    export STREAMLIT_SERVER_FILE_WATCHER_TYPE=none
fi
exec python -I -m streamlit run streamlit.py \
    --server.headless=true --browser.gatherUsageStats=false \
    --server.address="${HOST:-127.0.0.1}" --server.port="${PORT:-8501}"
