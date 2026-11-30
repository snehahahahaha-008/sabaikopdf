from fastapi import FastAPI, File, Form, HTTPException, UploadFile
import pymupdf

app = FastAPI(title="SabaikoPDF API")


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
        start += chunk_size - overlap  # step forward, keeping 100 chars overlap

    return chunks


@app.get("/")
def home():
    return {"message": "Namaste from SabaikoPDF backend!"}


@app.post("/upload")
async def upload_pdf(
    file: UploadFile = File(...),
    tags: str = Form(default="")
):
    # 1. Check that the user actually uploaded a PDF
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    # 2. Read the PDF from memory using PyMuPDF
    pdf_bytes = await file.read()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")

    # 3. Turn "legal, passport" into ["legal", "passport"]
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    # 4. Loop through every page (starting at page 1!) and cut into chunks
    all_chunks = []
    total_pages = len(doc)

    for page_num, page in enumerate(doc, start=1):
        page_text = page.get_text("text").strip()

        # Skip blank/scanned pages for now (we'll add OCR in Mini-Project 4!)
        if not page_text:
            continue

        pieces = chunk_text(page_text)
        for idx, piece in enumerate(pieces):
            all_chunks.append({
                "filename": file.filename,
                "page": page_num,
                "chunk_index": idx,
                "tags": tag_list,
                "text": piece,
            })

    doc.close()

    return {
        "filename": file.filename,
        "total_pages": total_pages,
        "total_chunks": len(all_chunks),
        "tags": tag_list,
        "preview_chunks": all_chunks[:3],  # show first 3 chunks as a preview
    }