import { useEffect, useRef } from "react";
import { BookOpen, FileText, Sparkles, X } from "lucide-react";

import type { Citation } from "../types/api";

interface EvidenceInspectorProps {
  citations: Citation[];
  highlightedIndex: number | null;
  onSelectIndex: (index: number) => void;
  onClose: () => void;
}

export function EvidenceInspector({
  citations,
  highlightedIndex,
  onSelectIndex,
  onClose,
}: EvidenceInspectorProps) {
  const cardRefs = useRef<Map<number, HTMLDivElement | null>>(new Map());

  useEffect(() => {
    if (highlightedIndex === null) return;
    const node = cardRefs.current.get(highlightedIndex);
    if (node) {
      node.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [highlightedIndex, citations]);

  return (
    <aside className="flex h-full w-full flex-col border-l border-slate-200 bg-white sm:w-96">
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 px-4">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            Source Evidence Inspector
          </h3>
          {citations.length > 0 && (
            <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-200">
              {citations.length}
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close evidence inspector"
          className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="thin-scrollbar flex-1 space-y-3 overflow-y-auto p-4">
        {citations.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center px-4 py-12 text-center">
            <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
              <Sparkles className="h-5 w-5" />
            </div>
            <p className="text-xs font-semibold text-slate-700">
              No source evidence selected
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Ask a question or click any inline{" "}
              <span className="font-semibold text-indigo-600">[Source N]</span>{" "}
              citation badge to inspect the exact policy excerpt and page number.
            </p>
          </div>
        ) : (
          citations.map((citation, idx) => {
            const isHighlighted = idx === highlightedIndex;
            const relevancePct = Math.max(
              0,
              Math.min(100, Math.round(citation.similarity_score * 100))
            );
            return (
              <div
                key={`${citation.document_id}-${citation.chunk_index}-${idx}`}
                ref={(el) => {
                  cardRefs.current.set(idx, el);
                }}
                onClick={() => onSelectIndex(idx)}
                className={`cursor-pointer rounded-2xl border p-3.5 transition ${
                  isHighlighted
                    ? "border-indigo-400 bg-indigo-50/40 ring-2 ring-indigo-500/20"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center rounded-lg bg-indigo-600 px-2 py-0.5 text-[11px] font-semibold text-white">
                    Source {idx + 1}
                  </span>

                  <div className="flex items-center gap-1.5">
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                      Page {citation.page_number}
                    </span>
                    <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                      {relevancePct}% match
                    </span>
                  </div>
                </div>

                <div className="mt-2.5 flex items-center gap-1.5 text-xs font-medium text-slate-800">
                  <FileText className="h-3.5 w-3.5 shrink-0 text-indigo-500" />
                  <span className="truncate" title={citation.filename}>
                    {citation.filename}
                  </span>
                </div>

                {/* Similarity Progress Bar */}
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-emerald-500 transition-all"
                    style={{ width: `${relevancePct}%` }}
                  />
                </div>

                <blockquote className="mt-3 rounded-xl border border-slate-200/80 bg-slate-50 px-3 py-2.5 text-xs leading-relaxed text-slate-700">
                  &ldquo;{citation.snippet}&rdquo;
                </blockquote>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
