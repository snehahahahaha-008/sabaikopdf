"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

const PdfReader = dynamic(() => import("../components/PdfReader"), {
  ssr: false,
});

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const DOCUMENT_TYPES = [
  "Legal",
  "Notes",
  "Health",
  "Agriculture",
  "Reports",
  "Literature",
  "Other",
];

interface DocumentItem {
  filename: string;
  max_page: number;
  chunks: number;
  tags: string[];
  created_at: string | null;
  file_url: string;
  file_available: boolean;
}

interface SourceItem {
  id: number;
  filename: string;
  page: number;
  chunk_index: number;
  similarity: number;
  snippet: string;
}

export default function HomePage() {
  const [mode, setMode] = useState<"read" | "ask" | "upload">("read");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [selectedTypeFilter, setSelectedTypeFilter] = useState<string>("All");
  const [activeDoc, setActiveDoc] = useState<DocumentItem | null>(null);
  const [activePage, setActivePage] = useState<number>(1);

  // Upload states
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<string>("Notes");
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Ask (Q&A) states
  const [question, setQuestion] = useState("");
  const [askFilename, setAskFilename] = useState<string>("ALL");
  const [asking, setAsking] = useState(false);
  const [answer, setAnswer] = useState("");
  const [answerFound, setAnswerFound] = useState<boolean | null>(null);
  const [sources, setSources] = useState<SourceItem[]>([]);

  useEffect(() => {
    let active = true;
    fetch(`${API_URL}/documents`)
      .then((res) => res.json())
      .then((data) => {
        if (active) setDocuments(data.documents || []);
      })
      .catch(() => {
        if (active) {
          setError("Could not reach backend. If Render was sleeping, wait 30s and refresh!");
        }
      })
      .finally(() => {
        if (active) setLoadingDocs(false);
      });

    return () => {
      active = false;
    };
  }, []);

  async function refreshDocuments() {
    const docsRes = await fetch(`${API_URL}/documents`);
    const docsData = await docsRes.json();
    setDocuments(docsData.documents || []);
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please select a PDF file.");
      return;
    }

    setUploading(true);
    setError("");
    setStatusMsg("");

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("tags", docType);

      const res = await fetch(`${API_URL}/upload`, {
        method: "POST",
        body: formData,
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Upload failed");
      }

      setStatusMsg(
        `"${data.filename}" added to ${docType} (${data.total_pages} pages, ${data.saved_chunks} indexed sections).`
      );
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refreshDocuments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong while uploading.");
    } finally {
      setUploading(false);
    }
  }

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) {
      setError("Please type a question in Nepali or English.");
      return;
    }

    setAsking(true);
    setError("");
    setAnswer("");
    setAnswerFound(null);
    setSources([]);

    try {
      const res = await fetch(`${API_URL}/ask/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question.trim(),
          filename: askFilename === "ALL" ? null : askFilename,
          top_k: 5,
          language: "auto",
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Failed to get answer");
      }

      // Read word-by-word Server-Sent Events (SSE)
      const reader = res.body?.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const rawLine of lines) {
            const line = rawLine.trim();
            if (!line.startsWith("data:")) continue;
            const jsonStr = line.slice(5).trim();
            if (!jsonStr) continue;

            const event = JSON.parse(jsonStr);
            if (event.type === "token") {
              setAnswer((prev) => prev + (event.text || ""));
            } else if (event.type === "done") {
              setAnswerFound(event.found ?? true);
              setSources(event.sources || []);
            } else if (event.type === "error") {
              throw new Error(event.detail || "Streaming error");
            }
          }
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong while asking.");
    } finally {
      setAsking(false);
    }
  }

  function openSourcePage(filename: string, page: number) {
    const existing = documents.find((d) => d.filename === filename);
    if (existing && !existing.file_available) {
      setError(
        `"${filename}" is indexed in Supabase, but its PDF file isn't on the server right now (Render clears files on sleep). Re-upload "${filename}" in Upload PDF to view page ${page}!`
      );
      return;
    }

    const docToOpen: DocumentItem = existing || {
      filename,
      max_page: page,
      chunks: 0,
      tags: [],
      created_at: null,
      file_url: `/files/${encodeURIComponent(filename)}`,
      file_available: true,
    };

    setError("");
    setActiveDoc(docToOpen);
    setActivePage(page);
    setMode("read");
  }

  const filterOptions = [
    "All",
    ...Array.from(new Set([...DOCUMENT_TYPES, ...documents.flatMap((d) => d.tags)])),
  ];

  const visibleDocs =
    selectedTypeFilter === "All"
      ? documents
      : documents.filter((d) => d.tags.includes(selectedTypeFilter));

  return (
    <div
      className="min-h-screen bg-cover bg-center bg-fixed text-[#1C1917] border-t-4 border-[#9B1C1C]"
      style={{ backgroundImage: "url('/books-bg.png')" }}
    >
      <div className="min-h-screen bg-[#FAF7F2]/75 backdrop-blur-[1px]">
        <div className="max-w-4xl mx-auto px-6 py-10 space-y-6">
          {/* Formal Top Header Card */}
          <header className="bg-[#FAF7F2]/92 backdrop-blur-sm border border-[#E5DDD0] rounded-lg p-6 shadow-sm flex flex-col sm:flex-row sm:items-end justify-between gap-6">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2.5">
                <span className="inline-block w-2.5 h-6 bg-[#9B1C1C] rounded-xs" />
                <h1 className="text-3xl font-semibold tracking-tight text-[#1C1917]">
                  सबैकोpdf
                </h1>
              </div>
              <p className="text-sm text-[#6B6257]">
                Upload PDFs to build your searchable library.
              </p>
            </div>

            <nav className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setMode("read");
                  setError("");
                }}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors cursor-pointer ${
                  mode === "read"
                    ? "bg-[#9B1C1C] text-white"
                    : "bg-white text-[#1C1917] border border-[#D8CFC0] hover:border-[#9B1C1C]"
                }`}
              >
                Read
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("ask");
                  setError("");
                }}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors cursor-pointer ${
                  mode === "ask"
                    ? "bg-[#9B1C1C] text-white"
                    : "bg-white text-[#1C1917] border border-[#D8CFC0] hover:border-[#9B1C1C]"
                }`}
              >
                Ask
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("upload");
                  setActiveDoc(null);
                  setError("");
                }}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors cursor-pointer ${
                  mode === "upload"
                    ? "bg-[#9B1C1C] text-white"
                    : "bg-white text-[#1C1917] border border-[#D8CFC0] hover:border-[#9B1C1C]"
                }`}
              >
                Upload PDF
              </button>
            </nav>
          </header>

          {error && (
            <div className="text-sm text-[#9B1C1C] bg-[#FDF2F2]/95 border border-[#F5C2C2] rounded-md px-4 py-3 shadow-sm">
              {error}
            </div>
          )}

          {/* READ VIEW: Open PDF Reader OR Library */}
          {mode === "read" && activeDoc && (
            <PdfReader
              key={`${activeDoc.filename}-${activePage}`}
              fileUrl={`${API_URL}${activeDoc.file_url}`}
              filename={activeDoc.filename}
              initialPage={activePage}
              onClose={() => setActiveDoc(null)}
            />
          )}

          {mode === "read" && !activeDoc && (
            <section className="space-y-4">
              <div className="bg-[#FAF7F2]/90 backdrop-blur-sm border border-[#E5DDD0] rounded-lg px-4 py-3 flex flex-wrap items-center gap-2 shadow-sm">
                <span className="text-xs uppercase tracking-wider text-[#6B6257] mr-1">
                  Document Type:
                </span>
                {filterOptions.map((type) => (
                  <button
                    key={type}
                    type="button"
                    onClick={() => setSelectedTypeFilter(type)}
                    className={`px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                      selectedTypeFilter === type
                        ? "bg-[#9B1C1C] text-white"
                        : "bg-white text-[#4A433B] border border-[#E5DDD0] hover:border-[#9B1C1C]"
                    }`}
                  >
                    {type}
                  </button>
                ))}
              </div>

              <div className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg divide-y divide-[#EFE9DF] shadow-sm">
                {loadingDocs ? (
                  <p className="p-8 text-sm text-[#6B6257]">Loading library...</p>
                ) : visibleDocs.length === 0 ? (
                  <div className="p-10 text-center space-y-4">
                    <p className="text-sm text-[#6B6257]">
                      No documents in this category yet.
                    </p>
                    <button
                      type="button"
                      onClick={() => setMode("upload")}
                      className="px-4 py-2 rounded-md bg-[#9B1C1C] hover:bg-[#7D1616] text-white text-sm font-medium cursor-pointer"
                    >
                      Upload PDF
                    </button>
                  </div>
                ) : (
                  visibleDocs.map((doc) => (
                    <div
                      key={doc.filename}
                      className="px-6 py-4 flex flex-wrap items-center justify-between gap-4 hover:bg-[#FCFBF8] transition-colors"
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2.5">
                          <h2 className="text-base font-medium text-[#1C1917]">
                            {doc.filename}
                          </h2>
                          {doc.tags.map((t) => (
                            <span
                              key={t}
                              className="px-2 py-0.5 rounded text-[11px] font-medium bg-[#FAF3E6] text-[#8B5E12] border border-[#EADBC0]"
                            >
                              {t}
                            </span>
                          ))}
                        </div>
                        <p className="text-xs text-[#6B6257]">
                          {doc.max_page} pages · {doc.chunks} indexed sections
                        </p>
                      </div>

                      {doc.file_available ? (
                        <button
                          type="button"
                          onClick={() => {
                            setActiveDoc(doc);
                            setActivePage(1);
                          }}
                          className="px-4 py-1.5 rounded-md bg-[#9B1C1C] hover:bg-[#7D1616] text-white text-xs font-medium transition-colors cursor-pointer"
                        >
                          Read
                        </button>
                      ) : (
                        <span className="text-xs text-[#8B5E12]">
                          Re-upload file to read
                        </span>
                      )}
                    </div>
                  ))
                )}
              </div>
            </section>
          )}

          {/* ASK VIEW (Q&A + Streaming + Click-to-Page Citations) */}
          {mode === "ask" && (
            <section className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg p-6 md:p-8 shadow-sm space-y-6">
              <div className="pb-4 border-b border-[#EFE9DF]">
                <h2 className="text-lg font-semibold text-[#1C1917]">
                  Ask Your Library
                </h2>
                <p className="text-xs text-[#6B6257] mt-1">
                  Ask in Nepali or English. Answers come strictly from your uploaded PDFs with page citations.
                </p>
              </div>

              <form onSubmit={handleAsk} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium uppercase tracking-wider text-[#6B6257] mb-2">
                    Search Inside
                  </label>
                  <select
                    value={askFilename}
                    onChange={(e) => setAskFilename(e.target.value)}
                    className="w-full rounded-md border border-[#D8CFC0] bg-white px-3 py-2 text-sm text-[#1C1917] focus:outline-none focus:border-[#9B1C1C]"
                  >
                    <option value="ALL">All uploaded documents</option>
                    {documents.map((doc) => (
                      <option key={doc.filename} value={doc.filename}>
                        {doc.filename}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium uppercase tracking-wider text-[#6B6257] mb-2">
                    Your Question
                  </label>
                  <div className="flex flex-col sm:flex-row gap-3">
                    <input
                      type="text"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="e.g. नागरिकता कसरी बनाउने? or What documents are required?"
                      className="flex-1 rounded-md border border-[#D8CFC0] bg-white px-3.5 py-2.5 text-sm text-[#1C1917] focus:outline-none focus:border-[#9B1C1C]"
                    />
                    <button
                      type="submit"
                      disabled={asking}
                      className="px-6 py-2.5 rounded-md bg-[#9B1C1C] hover:bg-[#7D1616] text-white text-sm font-medium disabled:opacity-50 transition-colors cursor-pointer shrink-0"
                    >
                      {asking ? "Searching..." : "Ask"}
                    </button>
                  </div>
                </div>
              </form>

              {/* Answer & Clickable Sources */}
              {(answer || asking) && (
                <div className="bg-[#FAF7F2] border border-[#E5DDD0] border-l-4 border-l-[#9B1C1C] rounded-md p-5 space-y-4">
                  {answerFound === false && (
                    <span className="inline-block px-2.5 py-0.5 rounded text-[11px] font-medium bg-[#FAF3E6] text-[#8B5E12] border border-[#EADBC0]">
                      Not found in your uploaded documents
                    </span>
                  )}

                  <p className="text-sm leading-relaxed text-[#1C1917] whitespace-pre-wrap">
                    {answer || "Thinking..."}
                  </p>

                  {sources.length > 0 && (
                    <div className="pt-3 border-t border-[#E5DDD0] space-y-2">
                      <p className="text-xs font-medium uppercase tracking-wider text-[#6B6257]">
                        Sources (click to jump to page):
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {sources.map((src, idx) => (
                          <button
                            key={`${src.id}-${idx}`}
                            type="button"
                            onClick={() => openSourcePage(src.filename, src.page)}
                            className="px-3 py-1.5 rounded-md bg-white border border-[#D8CFC0] hover:border-[#9B1C1C] text-xs font-medium text-[#9B1C1C] transition-colors cursor-pointer"
                            title={src.snippet}
                          >
                            {src.filename} · Page {src.page}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </section>
          )}

          {/* UPLOAD VIEW */}
          {mode === "upload" && (
            <section className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg p-6 md:p-8 max-w-2xl shadow-sm">
              <div className="pb-4 mb-6 border-b border-[#EFE9DF]">
                <h2 className="text-lg font-semibold text-[#1C1917]">
                  Add Document to Library
                </h2>
                <p className="text-xs text-[#6B6257] mt-1">
                  Supports any PDF — legal documents, study notes, manuals, reports, or books.
                </p>
              </div>

              <form onSubmit={handleUpload} className="space-y-5">
                <div>
                  <label className="block text-xs font-medium uppercase tracking-wider text-[#6B6257] mb-2">
                    Document Type
                  </label>
                  <select
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="w-full rounded-md border border-[#D8CFC0] bg-white px-3 py-2.5 text-sm text-[#1C1917] focus:outline-none focus:border-[#9B1C1C]"
                  >
                    {DOCUMENT_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {type}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium uppercase tracking-wider text-[#6B6257] mb-2">
                    Select PDF
                  </label>
                  <div className="border border-dashed border-[#D8CFC0] rounded-md p-4 bg-[#FAF7F2]">
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                      className="block w-full text-sm text-[#4A433B] file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:bg-[#9B1C1C] file:text-white file:text-xs file:font-medium hover:file:bg-[#7D1616] cursor-pointer"
                    />
                  </div>
                </div>

                <div className="flex items-center gap-3 pt-2">
                  <button
                    type="submit"
                    disabled={uploading}
                    className="px-5 py-2.5 rounded-md bg-[#9B1C1C] hover:bg-[#7D1616] text-white text-sm font-medium disabled:opacity-50 transition-colors cursor-pointer"
                  >
                    {uploading ? "Indexing PDF..." : "Upload PDF"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("read")}
                    className="px-4 py-2.5 rounded-md border border-[#D8CFC0] text-sm text-[#4A433B] hover:border-[#9B1C1C] cursor-pointer"
                  >
                    Back to Library
                  </button>
                </div>
              </form>

              {statusMsg && (
                <div className="mt-5 text-sm text-[#1C1917] bg-[#FAF3E6] border border-[#EADBC0] rounded-md p-3.5 flex items-center justify-between gap-3">
                  <span>{statusMsg}</span>
                  <button
                    type="button"
                    onClick={() => setMode("ask")}
                    className="text-xs font-semibold text-[#9B1C1C] underline cursor-pointer shrink-0"
                  >
                    Ask a question →
                  </button>
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}