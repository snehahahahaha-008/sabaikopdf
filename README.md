# सबैकोpdf 

"Ask Any Document, In Any Language, Even Offline"

A full-stack RAG web app where users upload PDFs (Nepali or English, digital, scanned, or Preeti font) and ask questions in Nepali or English to get cited answers with click-to-page PDF viewing.

- **Live App:** https://sabaikopdf.pages.dev
- **Backend API Docs:** https://your-render-url.onrender.com/docs

## Team
- **Sneha:** Documents side (Upload, Vector Storage, Preeti-to-Unicode, Scanned OCR, Library UI, `react-pdf` Reader, Frontend & Render Deploy)
- **Shiba:** Questions & Offline side (RAG Q&A, SSE Streaming, Offline Endpoints, Telegram Bot)

## Features
- **Upload & Categorize PDFs:** Supports Legal, Notes, Health, Agriculture, Reports, Literature, and Other document types.
- **Preeti-to-Unicode Converter:** Automatically converts legacy Preeti/Kantipur font PDFs into clean Unicode Devanagari.
- **Scanned PDF OCR:** Reads image-only/scanned PDFs in Nepali and English using Gemini Vision.
- **Multilingual Q&A (Streaming):** Ask in Nepali or English and get grounded answers streamed word-by-word with `[Page X]` citations.
- **In-App PDF Reader:** Click any document or source citation to jump straight to that exact page with zoom controls.
- **Offline & Bot Ready:** Includes `/offline/documents`, `/offline/bundle`, `/ask/batch`, and Telegram bot support.

## Tech Stack
- **Frontend:** Next.js 16, TypeScript, Tailwind CSS, `react-pdf` (deployed on Cloudflare Pages)
- **Backend:** FastAPI, Uvicorn, PyMuPDF (deployed on Render via Docker)
- **AI & Embeddings:** Gemini API (`gemini-embedding-001` 768-dim + `gemini-3.5-flash-lite`)
- **Vector Database:** Supabase (`pgvector`)

---

## Local Setup

### 1. Backend (`backend/`)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
Copy `backend/.env.example` to `backend/.env` and add your keys:
```env
GEMINI_API_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
SUPABASE_URL
SUPABASE_KEY
FRONTEND_URL
```
Run backend:
```powershell
python -m uvicorn app.main:app --reload
```

### 2. Frontend (`frontend/`)
```powershell
cd frontend
npm install
```
Create `frontend/.env.local`:
```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```
Run frontend:
```powershell
npm run dev
```

---

## Development Log
- **Nov 29, 2026:** Initialized repo, `.gitignore`, project structure, and free Gemini + Supabase `pgvector` stack.
- **Nov 30, 2026:** Built FastAPI `/upload` PDF chunker, Supabase `pgvector` storage, Gemini embeddings with `429` auto-retry, and `/search-test`.
- **Dec 1–3, 2026:** Built Next.js crimson & ivory UI, in-app `react-pdf` reader, integrated Shiba's `/ask`, `/ask/stream`, and `/offline` routers, and deployed backend to Render.
- **Dec 4, 2026:** Added Preeti-to-Unicode converter (`preeti.py`) and scanned PDF OCR (`ocr.py`), fixed language enforcement, and deployed frontend to Cloudflare Pages.