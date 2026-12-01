from collections import defaultdict
from typing import Callable, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.rag import AskRequest, AskResponse, answer_question


class DocumentSummary(BaseModel):
    filename: str
    total_chunks: int
    pages: list[int]
    tags: list[str]


class OfflineChunk(BaseModel):
    id: int
    page: int
    chunk_index: int
    content: str


class OfflineBundleResponse(BaseModel):
    filename: str
    tags: list[str]
    total_chunks: int
    chunks: list[OfflineChunk]


class OfflineQueueItem(BaseModel):
    client_id: str = Field(..., min_length=1, description="Client-generated ID for offline sync")
    question: str = Field(..., min_length=1)
    filename: Optional[str] = Field(default=None, examples=[None])
    top_k: int = Field(default=5, ge=1, le=15)
    language: Optional[str] = Field(default="auto", examples=["auto"])
    queued_at: Optional[str] = Field(default=None, examples=[None])


class BatchAskRequest(BaseModel):
    items: list[OfflineQueueItem] = Field(..., min_length=1, max_length=20)


class BatchAskResult(BaseModel):
    client_id: str
    status: Literal["completed", "failed"]
    result: Optional[AskResponse] = None
    error: Optional[str] = None


class BatchAskResponse(BaseModel):
    total: int
    completed: int
    failed: int
    results: list[BatchAskResult]


def create_offline_router(
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
) -> APIRouter:
    router = APIRouter(tags=["Offline & Sync"])

    @router.get("/offline/documents", response_model=list[DocumentSummary])
    def list_offline_documents():
        """List uploaded PDFs available for offline bundling or filtered Q&A."""
        response = supabase.table("document_chunks").select("filename, page, tags").execute()
        rows = response.data or []

        grouped = defaultdict(lambda: {"chunks": 0, "pages": set(), "tags": set()})
        for row in rows:
            fname = row["filename"]
            grouped[fname]["chunks"] += 1
            if row.get("page") is not None:
                grouped[fname]["pages"].add(row["page"])
            for tag in row.get("tags") or []:
                grouped[fname]["tags"].add(tag)

        return [
            DocumentSummary(
                filename=fname,
                total_chunks=info["chunks"],
                pages=sorted(info["pages"]),
                tags=sorted(info["tags"]),
            )
            for fname, info in sorted(grouped.items())
        ]

    @router.get("/offline/bundle", response_model=OfflineBundleResponse)
    def get_offline_bundle(filename: str = Query(..., description="Exact PDF filename")):
        """Download extracted text chunks for a PDF so the frontend can search offline."""
        response = (
            supabase.table("document_chunks")
            .select("id, page, chunk_index, tags, content")
            .eq("filename", filename)
            .order("page")
            .order("chunk_index")
            .execute()
        )
        rows = response.data or []
        if not rows:
            raise HTTPException(status_code=404, detail=f"Document '{filename}' not found.")

        tags = sorted({tag for row in rows for tag in (row.get("tags") or [])})
        chunks = [
            OfflineChunk(
                id=row["id"],
                page=row["page"],
                chunk_index=row["chunk_index"],
                content=row["content"],
            )
            for row in rows
        ]

        return OfflineBundleResponse(
            filename=filename,
            tags=tags,
            total_chunks=len(chunks),
            chunks=chunks,
        )

    @router.post("/ask/batch", response_model=BatchAskResponse)
    def sync_offline_queue(req: BatchAskRequest):
        """Process a batch of questions queued offline once connectivity returns."""
        results: list[BatchAskResult] = []
        completed = 0
        failed = 0

        for item in req.items:
            try:
                ask_resp = answer_question(
                    gemini_client=gemini_client,
                    supabase=supabase,
                    embed_texts=embed_texts,
                    req=AskRequest(
                        question=item.question,
                        filename=item.filename,
                        top_k=item.top_k,
                        language=item.language,
                    ),
                )
                results.append(
                    BatchAskResult(
                        client_id=item.client_id,
                        status="completed",
                        result=ask_resp,
                    )
                )
                completed += 1
            except HTTPException as e:
                results.append(
                    BatchAskResult(
                        client_id=item.client_id,
                        status="failed",
                        error=str(e.detail),
                    )
                )
                failed += 1
            except Exception as e:
                results.append(
                    BatchAskResult(
                        client_id=item.client_id,
                        status="failed",
                        error=str(e),
                    )
                )
                failed += 1

        return BatchAskResponse(
            total=len(req.items),
            completed=completed,
            failed=failed,
            results=results,
        )

    return router