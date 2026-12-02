"use client";

import { useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";

// Loads PDF.js background worker matching the installed version
pdfjs.GlobalWorkerOptions.workerSrc = `https://unpkg.com/pdfjs-dist@${pdfjs.version}/build/pdf.worker.min.mjs`;

interface PdfReaderProps {
  fileUrl: string;
  filename: string;
  initialPage?: number;
  onClose: () => void;
}

export default function PdfReader({
  fileUrl,
  filename,
  initialPage = 1,
  onClose,
}: PdfReaderProps) {
  const [numPages, setNumPages] = useState<number>(0);
  const [pageNumber, setPageNumber] = useState<number>(initialPage);
  const [pageInput, setPageInput] = useState<string>(String(initialPage));
  const [scale, setScale] = useState<number>(1.0);
  const [loadError, setLoadError] = useState<string>("");

  function goToPage(target: number) {
    const clamped = Math.max(1, Math.min(target, numPages || target));
    setPageNumber(clamped);
    setPageInput(String(clamped));
  }

  function handlePageJump(e: React.FormEvent) {
    e.preventDefault();
    const parsed = parseInt(pageInput, 10);
    if (!Number.isNaN(parsed)) {
      goToPage(parsed);
    }
  }

  return (
    <section className="bg-white/95 backdrop-blur-sm border border-[#E5DDD0] rounded-lg shadow-sm overflow-hidden">
      {/* Top Reader Toolbar */}
      <div className="bg-[#FAF7F2] border-b border-[#E5DDD0] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1.5 rounded-md border border-[#D8CFC0] bg-white text-xs font-medium text-[#1C1917] hover:border-[#9B1C1C] cursor-pointer shrink-0"
          >
            ← Library
          </button>
          <h2 className="text-sm font-semibold text-[#1C1917] truncate">
            {filename}
          </h2>
        </div>

        {/* Page Jump & Zoom Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={pageNumber <= 1}
            onClick={() => goToPage(pageNumber - 1)}
            className="px-2.5 py-1 rounded border border-[#D8CFC0] bg-white text-xs disabled:opacity-40 hover:border-[#9B1C1C] cursor-pointer"
          >
            Prev
          </button>

          <form onSubmit={handlePageJump} className="flex items-center gap-1.5 text-xs">
            <span className="text-[#6B6257]">Page</span>
            <input
              type="text"
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value)}
              className="w-12 text-center rounded border border-[#D8CFC0] bg-white py-1 text-xs focus:outline-none focus:border-[#9B1C1C]"
            />
            <span className="text-[#6B6257]">of {numPages || "..."}</span>
          </form>

          <button
            type="button"
            disabled={numPages > 0 && pageNumber >= numPages}
            onClick={() => goToPage(pageNumber + 1)}
            className="px-2.5 py-1 rounded border border-[#D8CFC0] bg-white text-xs disabled:opacity-40 hover:border-[#9B1C1C] cursor-pointer"
          >
            Next
          </button>

          <div className="h-4 w-px bg-[#E5DDD0] mx-1" />

          <button
            type="button"
            onClick={() => setScale((s) => Math.max(0.6, Number((s - 0.15).toFixed(2))))}
            className="px-2 py-1 rounded border border-[#D8CFC0] bg-white text-xs hover:border-[#9B1C1C] cursor-pointer"
            title="Zoom out"
          >
            −
          </button>
          <span className="text-xs text-[#6B6257] w-10 text-center">
            {Math.round(scale * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setScale((s) => Math.min(2.0, Number((s + 0.15).toFixed(2))))}
            className="px-2 py-1 rounded border border-[#D8CFC0] bg-white text-xs hover:border-[#9B1C1C] cursor-pointer"
            title="Zoom in"
          >
            +
          </button>
        </div>
      </div>

      {/* PDF Canvas Area */}
      <div className="bg-[#EFEAE0] p-4 md:p-6 flex justify-center overflow-auto max-h-[75vh]">
        {loadError ? (
          <p className="text-sm text-[#9B1C1C] bg-white p-4 rounded border border-[#F5C2C2]">
            {loadError}
          </p>
        ) : (
          <Document
            file={fileUrl}
            onLoadSuccess={({ numPages }) => setNumPages(numPages)}
            onLoadError={(err) => setLoadError(`Could not open PDF: ${err.message}`)}
            loading={<p className="text-sm text-[#6B6257] py-10">Opening PDF...</p>}
          >
            <Page
              pageNumber={pageNumber}
              scale={scale}
              width={680}
              renderTextLayer={false}
              renderAnnotationLayer={false}
              className="shadow-md border border-[#D8CFC0] bg-white"
            />
          </Document>
        )}
      </div>
    </section>
  );
}