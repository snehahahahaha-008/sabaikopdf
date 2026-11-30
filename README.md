
# सबैकोpdf (Multilingual Document Q&A)

"Ask Any Document, In Any Language, Even Offline"

A RAG-based web app where users upload PDFs (English or Nepali) and ask questions in Nepali or English, receiving cited answers with clickable page numbers and offline queue support.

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



