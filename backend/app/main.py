import os
import time
from app.offline import create_offline_router
from fastapi.middleware.cors import CORSMiddleware
from app.rag import create_qa_router
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from google import genai
from google.genai import types
import pymupdf
from supabase import create_client

# 1. Load secret keys from backend/.env
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

app = FastAPI(title="SabaikoPDF API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        os.getenv("FRONTEND_URL", "http://localhost:3000"),
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """Cut long text into ~800-character pieces with a tiny overlap."""
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start += chunk_size - overlap

    return chunks


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    """Turn texts into 768-number meaning vectors (auto-waits if free limit is hit)."""
    vectors = []
    batch_size = 20

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]

        for attempt in range(5):
            try:
                print(f"Embedding chunks {i + 1} to {i + len(batch)} of {len(texts)}...")
                result = gemini_client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=768,
                    ),
                )
                for emb in result.embeddings:
                    vectors.append(emb.values)
                break
            except Exception as e:
                if "429" in str(e) and attempt < 4:
                    print("Gemini free limit hit — waiting 20 seconds to continue...")
                    time.sleep(20)
                else:
                    raise

    return vectors


@app.get("/")
def home():
    return {"message": "Namaste from SabaikoPDF backend!"}


@app.post("/upload")
async def upload_pdf(
    file: UploadFile = File(...),
    tags: str = Form(default=""),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    # Read PDF page by page
    pdf_bytes = await file.read()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    all_chunks = []
    total_pages = len(doc)

    for page_num, page in enumerate(doc, start=1):
        page_text = page.get_text("text").strip()
        if not page_text:
            continue

        for idx, piece in enumerate(chunk_text(page_text)):
            all_chunks.append({
                "filename": file.filename,
                "page": page_num,
                "chunk_index": idx,
                "tags": tag_list,
                "content": piece,
            })

    doc.close()

    if not all_chunks:
        return {
            "filename": file.filename,
            "total_pages": total_pages,
            "saved_chunks": 0,
            "message": "No readable text found (might be a scanned PDF!).",
        }

    # Turn every chunk into 768 meaning numbers
    texts = [c["content"] for c in all_chunks]
    vectors = embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    # Combine each chunk with its vector and save to Supabase
    rows = [{**chunk, "embedding": vector} for chunk, vector in zip(all_chunks, vectors)]
    for i in range(0, len(rows), 50):
        supabase.table("document_chunks").insert(rows[i : i + 50]).execute()

    return {
        "filename": file.filename,
        "total_pages": total_pages,
        "saved_chunks": len(rows),
        "tags": tag_list,
    }


@app.get("/search-test")
def search_test(query: str, limit: int = 5):
    """Search saved PDFs in English or Nepali!"""
    query_vector = embed_texts([query], task_type="RETRIEVAL_QUERY")[0]

    response = supabase.rpc(
        "match_documents",
        {"query_embedding": query_vector, "match_count": limit},
    ).execute()

    return {"query": query, "results": response.data}

app.include_router(create_qa_router(gemini_client, supabase, embed_texts))
app.include_router(create_offline_router(gemini_client, supabase, embed_texts))