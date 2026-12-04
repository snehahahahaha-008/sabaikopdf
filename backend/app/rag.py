import json
import os
import time
from typing import Callable, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from google.genai import types
from pydantic import BaseModel, Field

PRIMARY_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACK_GEMINI_MODELS = [
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

# Skip temporarily exhausted/busy models in 0ms on subsequent requests
_model_cooldown_until: dict[str, float] = {}


def _get_model_candidates() -> list[str]:
    now = time.time()
    seen = set()
    ordered = []
    for name in [PRIMARY_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS]:
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)

    available = [m for m in ordered if _model_cooldown_until.get(m, 0.0) <= now]
    return available if available else ordered


def _mark_cooldown(model_name: str, err: str) -> None:
    now = time.time()
    if "404" in err or "NOT_FOUND" in err:
        _model_cooldown_until[model_name] = now + 86400
    elif "PerDay" in err or "per day" in err.lower():
        _model_cooldown_until[model_name] = now + 1800
    else:
        _model_cooldown_until[model_name] = now + 60


def _is_nepali_text(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question in English or Nepali")
    filename: Optional[str] = Field(
        default=None,
        examples=[None],
        description="Optional PDF filename filter",
    )
    top_k: int = Field(default=5, ge=1, le=15, description="Number of chunks to retrieve")
    language: Optional[str] = Field(
        default="auto",
        examples=["auto"],
        description="Response language: 'auto', 'ne', or 'en'",
    )


class SourceCitation(BaseModel):
    id: int
    filename: str
    page: int
    chunk_index: int
    similarity: float
    snippet: str


class AskResponse(BaseModel):
    question: str
    answer: str
    found: bool
    sources: list[SourceCitation]
    model: str


class _LLMOutput(BaseModel):
    answer: str
    found: bool


def retrieve_chunks(
    supabase,
    embed_texts: Callable[..., list[list[float]]],
    question: str,
    top_k: int = 5,
    filename: Optional[str] = None,
) -> list[dict]:
    """Embed the user's question and fetch top matching chunks from Supabase."""
    query_vector = embed_texts([question], task_type="RETRIEVAL_QUERY")[0]

    rpc_params: dict = {
        "query_embedding": query_vector,
        "match_count": top_k,
    }
    if filename:
        rpc_params["filter_filename"] = filename

    response = supabase.rpc("match_documents", rpc_params).execute()
    return response.data or []


def _chunks_to_sources(chunks: list[dict]) -> list[SourceCitation]:
    sources: list[SourceCitation] = []
    for chunk in chunks:
        content = chunk.get("content", "").strip()
        snippet = content[:240] + ("..." if len(content) > 240 else "")
        sources.append(
            SourceCitation(
                id=chunk["id"],
                filename=chunk["filename"],
                page=chunk["page"],
                chunk_index=chunk["chunk_index"],
                similarity=round(float(chunk.get("similarity", 0.0)), 4),
                snippet=snippet,
            )
        )
    return sources


def _language_rule(language: Optional[str], question: str = "") -> str:
    if language == "ne":
        return "You MUST answer strictly in Nepali (Devanagari script)."
    if language == "en":
        return "You MUST answer strictly in English."
    if _is_nepali_text(question):
        return "You MUST answer strictly in Nepali (Devanagari script). Do NOT reply in English."
    return "You MUST answer strictly in English. Do NOT reply in Nepali."



def _format_user_prompt(question: str, chunks: list[dict]) -> str:
    context_blocks = []
    for idx, chunk in enumerate(chunks, start=1):
        context_blocks.append(
            f"[Excerpt {idx}] File: {chunk['filename']} | Page: {chunk['page']}\n"
            f"{chunk['content']}"
        )

    return (
        "Document Excerpts:\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nUser Question: {question}"
    )


def _build_prompt(question: str, chunks: list[dict], language: Optional[str]) -> tuple[str, str]:
    system_instruction = (
        "You are SabaikoPDF (सबैकोpdf), an accurate assistant for Nepali legal, government, and general PDF documents.\n"
        "Rules:\n"
        "1. Answer ONLY using the provided document excerpts. Do NOT use outside knowledge or guess.\n"
        "2. If the excerpts do NOT contain enough information to answer the question, set found=false and clearly "
        "state in the answer that the information was not found in the uploaded document(s).\n"
        "3. When information IS found, set found=true and cite page numbers inline right after facts like [Page X] "
        "(or [filename, Page X] if multiple documents are used).\n"
        f"4. {_language_rule(language, question)}"
    )
    return system_instruction, _format_user_prompt(question, chunks)


def _build_stream_prompt(question: str, chunks: list[dict], language: Optional[str]) -> tuple[str, str]:
    system_instruction = (
        "You are SabaikoPDF (सबैकोpdf), an accurate assistant for Nepali legal, government, and general PDF documents.\n"
        "Rules:\n"
        "1. Answer ONLY using the provided document excerpts. Do NOT use outside knowledge or guess.\n"
        "2. If the excerpts do NOT contain enough information to answer the question, start your response with the "
        "exact prefix '[NOT_FOUND] ' and then clearly state in the user's language that the information was not found "
        "in the uploaded document(s).\n"
        "3. When information IS found, do NOT include '[NOT_FOUND]'. Cite page numbers inline right after facts "
        "like [Page X] (or [filename, Page X] if multiple documents are used).\n"
        f"4. {_language_rule(language, question)}"
    )
    return system_instruction, _format_user_prompt(question, chunks)


def _generate_with_fallback(
    gemini_client,
    system_instruction: str,
    user_prompt: str,
) -> tuple[str, str]:
    """Try healthy models in order and put failing models on cooldown."""
    last_error = None

    for model_name in _get_model_candidates():
        try:
            response = gemini_client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=_LLMOutput,
                ),
            )
            return (response.text or "").strip(), model_name
        except Exception as e:
            last_error = e
            err = str(e)
            if any(code in err for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "404", "NOT_FOUND")):
                _mark_cooldown(model_name, err)
                print(f"Skipping {model_name} (cooldown applied): {err[:120]}")
                continue
            raise HTTPException(status_code=502, detail=f"Gemini API error: {e}")

    raise HTTPException(status_code=502, detail=f"All Gemini models failed. Last error: {last_error}")


def _iter_stream_tokens(gemini_client, system_instruction: str, user_prompt: str):
    """Yield (token_text, model_name), falling back before first token if a model fails."""
    last_error = None

    for model_name in _get_model_candidates():
        emitted = False
        try:
            stream = gemini_client.models.generate_content_stream(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.2,
                ),
            )
            for chunk in stream:
                text = getattr(chunk, "text", None) or ""
                if text:
                    emitted = True
                    yield text, model_name
            return
        except Exception as e:
            last_error = e
            err = str(e)
            if not emitted and any(
                code in err for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "404", "NOT_FOUND")
            ):
                _mark_cooldown(model_name, err)
                print(f"Stream skipping {model_name}: {err[:120]}")
                continue
            raise

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def answer_question(
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
    req: AskRequest,
) -> AskResponse:
    """Run full RAG pipeline: embed -> retrieve -> grounded Gemini answer with citations."""
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    chunks = retrieve_chunks(
        supabase=supabase,
        embed_texts=embed_texts,
        question=question,
        top_k=req.top_k,
        filename=req.filename,
    )

    if not chunks:
        use_nepali = req.language == "ne" or (req.language != "en" and _is_nepali_text(question))
        no_doc_msg = (
            "अपलोड गरिएको कागजातमा कुनै सान्दर्भिक जानकारी भेटिएन।"
            if use_nepali
            else "No matching document excerpts were found. Please upload a relevant PDF first."
        )
        return AskResponse(
            question=question,
            answer=no_doc_msg,
            found=False,
            sources=[],
            model=PRIMARY_GEMINI_MODEL,
        )

    system_instruction, user_prompt = _build_prompt(question, chunks, req.language)
    raw_text, used_model = _generate_with_fallback(gemini_client, system_instruction, user_prompt)

    try:
        parsed = json.loads(raw_text)
        answer_text = parsed.get("answer", raw_text)
        found = bool(parsed.get("found", True))
    except Exception:
        answer_text = raw_text
        found = True

    sources = _chunks_to_sources(chunks) if found else []

    return AskResponse(
        question=question,
        answer=answer_text,
        found=found,
        sources=sources,
        model=used_model,
    )


def stream_answer_question(
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
    req: AskRequest,
):
    """Stream RAG answer tokens via SSE, followed by cited sources."""
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    chunks = retrieve_chunks(
        supabase=supabase,
        embed_texts=embed_texts,
        question=question,
        top_k=req.top_k,
        filename=req.filename,
    )

    def event_generator():
        if not chunks:
            use_nepali = req.language == "ne" or (req.language != "en" and _is_nepali_text(question))
            no_doc_msg = (
                "अपलोड गरिएको कागजातमा कुनै सान्दर्भिक जानकारी भेटिएन।"
                if use_nepali
                else "No matching document excerpts were found. Please upload a relevant PDF first."
            )
            yield _sse({"type": "token", "text": no_doc_msg})
            yield _sse({"type": "done", "found": False, "sources": [], "model": PRIMARY_GEMINI_MODEL})
            return

        system_instruction, user_prompt = _build_stream_prompt(question, chunks, req.language)
        not_found_prefix = "[NOT_FOUND]"
        buffer = ""
        prefix_checked = False
        found = True
        used_model = PRIMARY_GEMINI_MODEL

        try:
            for text_piece, model_name in _iter_stream_tokens(
                gemini_client, system_instruction, user_prompt
            ):
                used_model = model_name
                if not prefix_checked:
                    buffer += text_piece
                    if len(buffer) < len(not_found_prefix) + 1:
                        continue
                    prefix_checked = True
                    if buffer.startswith(not_found_prefix):
                        found = False
                        remainder = buffer[len(not_found_prefix) :].lstrip()
                        if remainder:
                            yield _sse({"type": "token", "text": remainder})
                    else:
                        yield _sse({"type": "token", "text": buffer})
                else:
                    yield _sse({"type": "token", "text": text_piece})

            if not prefix_checked and buffer:
                if buffer.startswith(not_found_prefix):
                    found = False
                    remainder = buffer[len(not_found_prefix) :].lstrip()
                    if remainder:
                        yield _sse({"type": "token", "text": remainder})
                else:
                    yield _sse({"type": "token", "text": buffer})

            sources = [s.model_dump() for s in _chunks_to_sources(chunks)] if found else []
            yield _sse({"type": "done", "found": found, "sources": sources, "model": used_model})
        except Exception as e:
            yield _sse({"type": "error", "detail": f"Gemini streaming error: {e}"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def create_qa_router(
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
) -> APIRouter:
    router = APIRouter(tags=["Q&A"])

    @router.post("/ask", response_model=AskResponse)
    def ask_question(req: AskRequest):
        """Ask a question in English or Nepali and get a grounded answer with page citations."""
        return answer_question(gemini_client, supabase, embed_texts, req)

    @router.post("/ask/stream")
    def ask_question_stream(req: AskRequest):
        """Stream a grounded answer token-by-token (SSE) followed by cited sources."""
        return stream_answer_question(gemini_client, supabase, embed_texts, req)

    return router