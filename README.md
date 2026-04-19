# Civic Navigator (DVCQG)

Base frame for the hackathon demo described in `PROJECT_REQUIREMENTS.md`.

## Backend (FastAPI)

1. `python3.11 -m venv .venv && source .venv/bin/activate`
2. `pip install -r backend/requirements.txt`
3. `uvicorn backend.main:app --reload --port 8000`
4. Health check: `http://127.0.0.1:8000/health`

Environment variables (optional for the scaffold):

```bash
OPENROUTER_API_KEY=sk-or-...
TAVILY_API_KEY=tvly-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=google/gemini-2.0-flash-001
```

## Extension (Chrome MV3)

1. `cd extension`
2. `npm install`
3. `npm run build`
4. Chrome: `chrome://extensions` -> enable Developer mode -> Load unpacked -> select `extension/dist`
5. Open `https://dichvucong.gov.vn/`, click the extension icon to open the side panel.

Notes:

- Backend WS default: `ws://127.0.0.1:8000/ws/{session_id}`
- The scaffold runs without API keys using a minimal canned flow.
