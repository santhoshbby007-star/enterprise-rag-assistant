import { useRef, useState, type ChangeEvent, type DragEvent } from "react";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  Clock,
  FileText,
  Filter,
  Loader2,
  LogOut,
  MessageSquare,
  Plus,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";

import type { ChatSession, DocumentItem, Organization, User } from "../types/api";

interface SidebarProps {
  user: User;
  organization: Organization;
  sessions: ChatSession[];
  activeSessionId: string | null;
  documents: DocumentItem[];
  selectedDocIds: string[];
  uploading: boolean;
  uploadError: string | null;
  onDismissUploadError: () => void;
  onSignOut: () => void;
  onNewChat: () => void;
  onSelectSession: (sessionId: string) => void;
  onDeleteSession: (sessionId: string) => void;
  onUploadFile: (file: File) => void;
  onToggleDocSelection: (docId: string) => void;
  onClearDocSelection: () => void;
  onDeleteDocument: (docId: string) => void;
  onCloseMobile?: () => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatShortDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const now = new Date();
  const isToday =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();
  if (isToday) {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

export function Sidebar({
  user,
  organization,
  sessions,
  activeSessionId,
  documents,
  selectedDocIds,
  uploading,
  uploadError,
  onDismissUploadError,
  onSignOut,
  onNewChat,
  onSelectSession,
  onDeleteSession,
  onUploadFile,
  onToggleDocSelection,
  onClearDocSelection,
  onDeleteDocument,
  onCloseMobile,
}: SidebarProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onUploadFile(file);
    }
    e.target.value = "";
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    if (uploading) return;
    const file = e.dataTransfer.files?.[0];
    if (file) {
      onUploadFile(file);
    }
  };

  return (
    <aside className="flex h-full w-80 flex-col border-r border-slate-200 bg-white">
      {/* Organization & User Profile Header */}
      <div className="border-b border-slate-200 px-4 py-3.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <Building2 className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900">
                {organization.name}
              </p>
              <p className="truncate text-[11px] font-medium text-slate-500">
                @{organization.slug}
              </p>
            </div>
          </div>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 lg:hidden"
              aria-label="Close sidebar"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <div className="mt-3 flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2">
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-slate-800">
              {user.full_name}
            </p>
            <p className="truncate text-[11px] text-slate-500">
              {user.email} · <span className="uppercase">{user.role}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={onSignOut}
            title="Sign out"
            className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-100 hover:text-slate-900"
          >
            <LogOut className="h-3 w-3" />
            <span>Sign out</span>
          </button>
        </div>
      </div>

      {/* New Chat Button */}
      <div className="px-3.5 pt-3.5 pb-2">
        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" />
          <span>New Chat</span>
        </button>
      </div>

      {/* Chat History Section */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="flex min-h-[140px] flex-1 flex-col overflow-hidden border-b border-slate-200 px-3.5 py-2">
          <div className="mb-1.5 flex items-center justify-between px-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Chat History
            </span>
            <span className="text-[11px] text-slate-400">{sessions.length}</span>
          </div>

          <div className="thin-scrollbar flex-1 space-y-1 overflow-y-auto pr-1">
            {sessions.length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-slate-400">
                No conversations yet. Ask a policy question to begin.
              </p>
            ) : (
              sessions.map((session) => {
                const isActive = session.id === activeSessionId;
                return (
                  <div
                    key={session.id}
                    onClick={() => onSelectSession(session.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelectSession(session.id);
                      }
                    }}
                    className={`group flex cursor-pointer items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-left transition ${
                      isActive
                        ? "bg-indigo-50 text-indigo-900 ring-1 ring-indigo-200"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <MessageSquare
                        className={`h-3.5 w-3.5 shrink-0 ${
                          isActive ? "text-indigo-600" : "text-slate-400"
                        }`}
                      />
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium">
                          {session.title}
                        </p>
                        <p className="text-[10px] text-slate-400">
                          {formatShortDate(session.updated_at)}
                        </p>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteSession(session.id);
                      }}
                      aria-label={`Delete conversation ${session.title}`}
                      className="rounded-md p-1 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Document Knowledge Base Section */}
        <div className="flex min-h-[240px] flex-[1.2] flex-col overflow-hidden px-3.5 py-3">
          <div className="mb-2 flex items-center justify-between px-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Knowledge Base
            </span>
            <div className="flex items-center gap-1.5">
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                <Filter className="h-2.5 w-2.5" />
                {selectedDocIds.length === 0
                  ? "All Documents"
                  : `${selectedDocIds.length} Selected`}
              </span>
              {selectedDocIds.length > 0 && (
                <button
                  type="button"
                  onClick={onClearDocSelection}
                  className="text-[10px] font-semibold text-indigo-600 hover:text-indigo-500"
                >
                  Clear
                </button>
              )}
            </div>
          </div>

          {/* Drag & Drop PDF Upload Dropzone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!uploading) setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={() => {
              if (!uploading) fileInputRef.current?.click();
            }}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === "Enter" || e.key === " ") && !uploading) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={`mb-2.5 flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-3 py-3 text-center transition ${
              dragOver
                ? "border-indigo-500 bg-indigo-50/70"
                : "border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-indigo-50/40"
            } ${uploading ? "cursor-wait opacity-80" : ""}`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              onChange={handleFileChange}
              className="hidden"
            />
            {uploading ? (
              <div className="flex items-center gap-2 text-xs font-medium text-indigo-700">
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Uploading &amp; indexing PDF...</span>
              </div>
            ) : (
              <>
                <UploadCloud className="mb-1 h-5 w-5 text-indigo-500" />
                <p className="text-xs font-medium text-slate-700">
                  Drop PDF here or{" "}
                  <span className="text-indigo-600 underline decoration-indigo-300">
                    browse
                  </span>
                </p>
                <p className="mt-0.5 text-[10px] text-slate-400">
                  Max 20 MB · Page-indexed with pgvector
                </p>
              </>
            )}
          </div>

          {uploadError && (
            <div className="mb-2 flex items-start justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-[11px] text-rose-700">
              <div className="flex items-start gap-1.5">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-500" />
                <span>{uploadError}</span>
              </div>
              <button
                type="button"
                onClick={onDismissUploadError}
                className="text-rose-400 hover:text-rose-600"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* Document List */}
          <div className="thin-scrollbar flex-1 space-y-1.5 overflow-y-auto pr-1">
            {documents.length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-slate-400">
                No PDFs uploaded yet. Upload a policy document above.
              </p>
            ) : (
              documents.map((doc) => {
                const isSelected = selectedDocIds.includes(doc.id);
                const isIndexed = doc.status === "indexed";
                return (
                  <div
                    key={doc.id}
                    className={`group rounded-xl border p-2.5 transition ${
                      isSelected
                        ? "border-indigo-300 bg-indigo-50/50"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          disabled={!isIndexed}
                          onChange={() => onToggleDocSelection(doc.id)}
                          title={
                            isIndexed
                              ? "Filter Q&A to this document"
                              : "Only indexed documents can be filtered"
                          }
                          className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            <span
                              className="truncate text-xs font-medium text-slate-800"
                              title={doc.filename}
                            >
                              {doc.filename}
                            </span>
                          </div>

                          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                            {doc.status === "indexed" && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                                <CheckCircle2 className="h-2.5 w-2.5" />
                                indexed
                              </span>
                            )}
                            {doc.status === "processing" && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700 ring-1 ring-amber-200">
                                <Clock className="h-2.5 w-2.5 animate-pulse" />
                                processing
                              </span>
                            )}
                            {doc.status === "failed" && (
                              <span
                                title={doc.error_message || "Ingestion failed"}
                                className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700 ring-1 ring-rose-200"
                              >
                                <AlertCircle className="h-2.5 w-2.5" />
                                failed
                              </span>
                            )}

                            <span className="text-[10px] text-slate-500">
                              {doc.page_count}p · {formatFileSize(doc.file_size_bytes)}
                            </span>
                          </div>

                          {doc.status === "failed" && doc.error_message && (
                            <p className="mt-1 line-clamp-2 text-[10px] text-rose-600">
                              {doc.error_message}
                            </p>
                          )}
                        </div>
                      </label>

                      <button
                        type="button"
                        onClick={() => onDeleteDocument(doc.id)}
                        aria-label={`Delete ${doc.filename}`}
                        className="rounded-md p-1 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}
