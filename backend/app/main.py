import os
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
import pymupdf
from supabase import create_client

# 1. Load secret keys from backend/.env
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
from app.bot import create_telegram_router
from app.offline import create_offline_router
from app.rag import create_qa_router
from app.ocr import ocr_pdf_page
from app.preeti import looks_like_preeti, preeti_to_unicode

gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

# Folder where uploaded PDFs are saved so the PDF Viewer can open them
UPLOAD_DIR = BASE_DIR / "uploaded_pdfs"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="SabaikoPDF API")

# 2. Allow our Next.js website (port 3000) to talk to FastAPI (port 8000)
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

# 3. Make saved PDFs viewable at http://127.0.0.1:8000/files/<filename>
app.mount("/files", StaticFiles(directory=str(UPLOAD_DIR)), name="files")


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

    safe_filename = Path(file.filename).name
    pdf_bytes = await file.read()

    # Save PDF file on disk for the PDF Viewer
    (UPLOAD_DIR / safe_filename).write_bytes(pdf_bytes)

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    all_chunks = []
    total_pages = len(doc)

    for page_num, page in enumerate(doc, start=1):
     page_text = page.get_text("text").strip()

    
     if len(page_text) < 20:
         print(f"Page {page_num} looks scanned — running OCR...")
         ocr_text = ocr_pdf_page(gemini_client, page)
         if ocr_text:
             page_text = ocr_text

     if not page_text:
         continue

     
     font_names = [font[3] for font in page.get_fonts() if len(font) > 3]
     if looks_like_preeti(page_text, font_names):
         print(f"Converting Preeti font on page {page_num}...")
         page_text = preeti_to_unicode(page_text)

     for idx, piece in enumerate(chunk_text(page_text)):
            all_chunks.append({
                "filename": safe_filename,
                "page": page_num,
                "chunk_index": idx,
                "tags": tag_list,
                "content": piece,
            })

    doc.close()

    if not all_chunks:
        return {
            "filename": safe_filename,
            "total_pages": total_pages,
            "saved_chunks": 0,
            "file_url": f"/files/{safe_filename}",
            "message": "No readable text found (might be a scanned PDF!).",
        }

    texts = [c["content"] for c in all_chunks]
    vectors = embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    # Replace old chunks if re-uploading the same filename
    supabase.table("document_chunks").delete().eq("filename", safe_filename).execute()

    rows = [{**chunk, "embedding": vector} for chunk, vector in zip(all_chunks, vectors)]
    for i in range(0, len(rows), 50):
        supabase.table("document_chunks").insert(rows[i : i + 50]).execute()

    return {
        "filename": safe_filename,
        "total_pages": total_pages,
        "saved_chunks": len(rows),
        "tags": tag_list,
        "file_url": f"/files/{safe_filename}",
    }


@app.get("/documents")
def list_documents():
    """Return a clean list of all uploaded PDFs for the frontend library."""
    response = (
        supabase.table("document_chunks")
        .select("filename, page, tags, created_at")
        .execute()
    )

    docs = {}
    for row in response.data:
        name = row["filename"]
        if name not in docs:
            docs[name] = {
                "filename": name,
                "max_page": row["page"],
                "chunks": 0,
                "tags": row.get("tags") or [],
                "created_at": row.get("created_at"),
                "file_url": f"/files/{name}",
                "file_available": (UPLOAD_DIR / name).exists(),
            }
        docs[name]["chunks"] += 1
        if row["page"] > docs[name]["max_page"]:
            docs[name]["max_page"] = row["page"]

    return {"documents": list(docs.values())}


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
app.include_router(create_telegram_router(gemini_client, supabase, embed_texts))