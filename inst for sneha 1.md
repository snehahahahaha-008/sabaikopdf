```markdown
# SabaikoPDF — Backend Deployment & API Handoff Guide (For Sneha)

Hi Sneha! I've finished the Q&A, Streaming, Offline Queue, and Telegram Bot features on the backend (`app/rag.py`, `app/offline.py`, `app/bot.py`). Here are the steps to prep the repo for production, deploy the backend, and connect your Next.js frontend.

---

## Part 1: Prep `backend/` for Deployment

First, pull the latest changes:
```bash
git pull
```

### 1. Check `backend/requirements.txt`
Make sure `python-telegram-bot` is included at the bottom of `backend/requirements.txt`:
```text
fastapi
uvicorn
pymupdf
python-multipart
google-genai
supabase
python-dotenv
python-telegram-bot
```

### 2. Create `backend/Dockerfile`
```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
```

### 3. Create `backend/.dockerignore`
```text
venv/
.venv/
__pycache__/
*.pyc
.env
.env.*
!.env.example
```

### 4. Create `backend/.env.example` (template only — no real keys)
```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your_supabase_service_role_or_secret_key
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
FRONTEND_URL=http://localhost:3000
```

### 5. Update CORS in `backend/app/main.py`
Replace the `app.add_middleware(CORSMiddleware, ...)` block in `backend/app/main.py` so `FRONTEND_URL` supports comma-separated URLs (both Vercel production and local dev):

```python
frontend_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_URL", "http://localhost:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list({
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        *frontend_origins,
    }),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 6. Commit & Push
Run `git status` first to confirm `.env` and `venv/` are **not** listed, then push:
```bash
git add backend/requirements.txt backend/Dockerfile backend/.dockerignore backend/.env.example backend/app/
git commit -m "chore: add backend deployment config and production CORS"
git push
```

---

## Part 2: Deploy Backend on Render

1. Go to **Render Dashboard → New + → Web Service** and connect the `sabaikopdf` GitHub repo.
2. Configure:
   - **Root Directory:** `backend`
   - **Runtime:** `Python 3` (or `Docker` — both work)
   - If using Python 3:
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
3. Add **Environment Variables**:
   - `GEMINI_API_KEY` = *(your Gemini API key)*
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite` *(fastest & reliable on free tier)*
   - `SUPABASE_URL` = *(your Supabase project URL)*
   - `SUPABASE_KEY` = *(your Supabase service role / secret key)*
   - `FRONTEND_URL` = `http://localhost:3000` *(later update to `https://your-vercel-app.vercel.app,http://localhost:3000`)*
4. Click **Deploy Web Service**.
5. Once live, open `https://<your-service>.onrender.com/docs` to test all endpoints.

---

## Part 3: New Backend Endpoints Ready for Frontend

Base URL (local): `http://127.0.0.1:8000`  
Base URL (prod): `https://<your-service>.onrender.com`

### 1. Standard Q&A — `POST /ask`
Request:
```json
{
  "question": "नेपालमा स्याउ कहाँ फल्छ?",
  "filename": null,
  "top_k": 5,
  "language": "auto"
}
```
Response:
- `answer` (`string`): Grounded answer with inline `[Page X]` citations
- `found` (`boolean`): `false` if not found in uploaded PDFs
- `sources` (`array`): `[{ id, filename, page, chunk_index, similarity, snippet }]` — use `filename` + `page` for clickable PDF page jumps!
- `model` (`string`)

### 2. Streaming Q&A (SSE) — `POST /ask/stream`
Same request body as `/ask`. Streams `text/event-stream` lines:
- Token chunks: `data: {"type": "token", "text": "..."}`
- Final event: `data: {"type": "done", "found": true, "sources": [...], "model": "..."}`
- Error event: `data: {"type": "error", "detail": "..."}`

### 3. Offline Mode Endpoints
- `GET /offline/documents` — Lists all uploaded PDFs (`filename`, `total_chunks`, `pages`, `tags`) for the Library / document selector.
- `GET /offline/bundle?filename=<exact_name>` — Downloads all extracted chunks for a PDF so the frontend can cache them in IndexedDB for offline reading/search.
- `POST /ask/batch` — Syncs questions queued while offline:
  ```json
  {
    "items": [
      {
        "client_id": "offline-1",
        "question": "...",
        "filename": null,
        "top_k": 5,
        "language": "auto",
        "queued_at": "2026-12-01T12:00:00Z"
      }
    ]
  }
  ```

---

## Part 4: Running the Telegram Bot (Optional)
If running the Telegram Bot locally or on a worker service, set `TELEGRAM_BOT_TOKEN` in `.env` and run inside `backend/`:
```bash
python -m app.bot
```
```

---

*(Reminder for you before sending to Sneha: make sure you've committed and pushed your `app/rag.py`, `app/offline.py`, `app/bot.py`, and `app/main.py` changes to GitHub first so `git pull` pulls your code down for her!)*
