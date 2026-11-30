# सबैकोpdf (Multilingual Document Q&A)

"Ask Any Document, In Any Language, Even Offline"

A RAG-based web app for **Nepali legal & government forms** where users upload PDFs (English or Nepali) and ask questions in Nepali or English, getting cited answers with clickable page numbers.

## Team
- **Sneha:** Documents side (Upload, Vector Storage, OCR, Preeti-to-Unicode, Library, PDF Viewer, Frontend Deploy)
- **Chiba dai:** Questions & Offline side (RAG Q&A, Streaming, Offline Queue, Telegram Bot, Backend Deploy)

## Tech Stack
- **Backend:** FastAPI + Uvicorn + PyMuPDF
- **AI / Embeddings:** Gemini API (`gemini-embedding-001`, 768 dims)
- **Database:** Supabase (`pgvector`)
- **Frontend:** Next.js + TypeScript + Tailwind CSS *(coming next)*

---

## Backend Setup Guide (For Chiba dai & Local Dev)

1. Go into `backend/` and create a virtual environment:
   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   *(Mac/Linux: `source venv/bin/activate`)*

2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

3. Create `backend/.env` (never commit this file!) and add:
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   SUPABASE_URL=https://your-project-id.supabase.co
   SUPABASE_KEY=your_supabase_service_role_or_secret_key
   ```

4. Run the FastAPI server:
   ```powershell
   python -m uvicorn app.main:app --reload
   ```
   Open `http://127.0.0.1:8000/docs` to test endpoints!

---

## Database Schema (Supabase `pgvector`)
- **Table:** `document_chunks` (`id`, `filename`, `page`, `chunk_index`, `tags`, `content`, `embedding vector(768)`, `created_at`)
- **Search RPC Function:** `match_documents(query_embedding, match_count, filter_filename)` — returns top matching chunks with `similarity`.

## Current API Endpoints
- `GET /` — Health check
- `POST /upload` — Uploads a PDF, extracts text page-by-page, chunks (~800 chars), generates 768-dim Gemini embeddings (with auto-retry on free-tier 429 limits), and stores them in Supabase.
- `GET /search-test?query=...&limit=5` — Tests multilingual semantic search against `document_chunks`.

---

## Development Updates (Dev Log)
- **Nov 29, 2026 (Day 0):** Initialized GitHub repo, folder structure (`backend/`, `frontend/`, `sample_docs/`), `.gitignore`, and agreed on Nepali legal/government niche + free Gemini/Supabase stack.
- **Nov 30, 2026 (Mini-Project 1 & 2 - Sneha):** Built FastAPI `/upload` PDF extractor & chunker, set up Supabase `pgvector` table + `match_documents` RPC, connected Gemini Embeddings (`gemini-embedding-001`), added rate-limit retry handling, and tested `/search-test` successfully!