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

export default function HomePage() {
  const [mode, setMode] = useState<"read" | "upload">("read");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [selectedTypeFilter, setSelectedTypeFilter] = useState<string>("All");
  const [activeDoc, setActiveDoc] = useState<DocumentItem | null>(null);

  // Upload states
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<string>("Notes");
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    fetch(`${API_URL}/documents`)
      .then((res) => res.json())
      .then((data) => {
        if (active) setDocuments(data.documents || []);
      })
      .catch(() => {
        if (active) {
          setError("Could not connect to backend. Make sure uvicorn is running on port 8000.");
        }
      })
      .finally(() => {
        if (active) setLoadingDocs(false);
      });

    return () => {
      active = false;
    };
  }, []);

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

      const docsRes = await fetch(`${API_URL}/documents`);
      const docsData = await docsRes.json();
      setDocuments(docsData.documents || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong while uploading.");
    } finally {
      setUploading(false);
    }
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
      {/* Lighter warm veil so the real red books clearly show through like Photo 1 */}
      <div className="min-h-screen bg-[#FAF7F2]/65 backdrop-blur-[1px]">
        <div className="max-w-4xl mx-auto px-6 py-10 space-y-6">
          {/* Formal Top Header */}
          <header className="bg-[#FAF7F2]/92 backdrop-blur-sm border border-[#E5DDD0] rounded-lg p-6 shadow-sm flex flex-wrap items-center justify-between gap-4">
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

            {(mode === "upload" || activeDoc) && (
              <button
                type="button"
                onClick={() => {
                  setMode("read");
                  setActiveDoc(null);
                  setError("");
                }}
                className="px-4 py-2 rounded-md border border-[#D8CFC0] bg-white text-sm font-medium text-[#1C1917] hover:border-[#9B1C1C] cursor-pointer"
              >
                ← Back to Library
              </button>
            )}
          </header>

          {error && (
            <div className="text-sm text-[#9B1C1C] bg-[#FDF2F2]/95 border border-[#F5C2C2] rounded-md px-4 py-3 shadow-sm">
              {error}
            </div>
          )}

          {/* PDF READER VIEW */}
          {mode === "read" && activeDoc && (
            <PdfReader
              key={activeDoc.filename}
              fileUrl={`${API_URL}${activeDoc.file_url}`}
              filename={activeDoc.filename}
              initialPage={1}
              onClose={() => setActiveDoc(null)}
            />
          )}

          {/* LIBRARY VIEW */}
          {mode === "read" && !activeDoc && (
            <section className="space-y-4">
              {/* Single-row sideways Document Type selector */}
              <div className="bg-[#FAF7F2]/92 backdrop-blur-sm border border-[#E5DDD0] rounded-lg px-4 py-3 shadow-sm flex items-center gap-3">
                <span className="text-xs font-medium uppercase tracking-wider text-[#6B6257] shrink-0">
                  Document Type
                </span>
                <div className="flex items-center gap-1.5 overflow-x-auto whitespace-nowrap pb-0.5">
                  {filterOptions.map((type) => (
                    <button
                      key={type}
                      type="button"
                      onClick={() => setSelectedTypeFilter(type)}
                      className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer shrink-0 ${
                        selectedTypeFilter === type
                          ? "bg-[#9B1C1C] text-white"
                          : "bg-white text-[#4A433B] border border-[#E5DDD0] hover:border-[#9B1C1C]"
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>
              </div>

              {/* Library List Card */}
              <div className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg divide-y divide-[#EFE9DF] shadow-sm">
                {loadingDocs ? (
                  <p className="p-8 text-sm text-[#6B6257]">Loading library...</p>
                ) : visibleDocs.length === 0 ? (
                  <div className="p-10 text-center">
                    <p className="text-sm text-[#6B6257]">
                      No documents in this category yet.
                    </p>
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
                          onClick={() => setActiveDoc(doc)}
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

                {/* Single Upload PDF button cleanly placed at the bottom */}
                <div className="px-6 py-4 bg-[#FAF7F2]/80 rounded-b-lg flex items-center justify-between gap-4">
                  <span className="text-xs text-[#6B6257]">
                    Want to add another PDF to your library?
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setMode("upload");
                      setError("");
                    }}
                    className="px-4 py-2 rounded-md bg-[#9B1C1C] hover:bg-[#7D1616] text-white text-xs font-medium transition-colors cursor-pointer shrink-0"
                  >
                    Upload PDF
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* UPLOAD VIEW */}
          {mode === "upload" && (
            <section className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg p-6 md:p-8 max-w-2xl mx-auto shadow-sm">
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
                    onClick={() => setMode("read")}
                    className="text-xs font-semibold text-[#9B1C1C] underline cursor-pointer shrink-0"
                  >
                    Read now →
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