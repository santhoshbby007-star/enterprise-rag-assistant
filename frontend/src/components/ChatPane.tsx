import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle,
  BookOpen,
  Bot,
  Filter,
  Loader2,
  Menu,
  PanelRightClose,
  PanelRightOpen,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  User as UserIcon,
  Zap,
} from "lucide-react";

import type { ChatMessage } from "../types/api";

interface ChatPaneProps {
  sessionTitle: string | null;
  messages: ChatMessage[];
  loadingMessages: boolean;
  streaming: boolean;
  chatError: string | null;
  indexedDocCount: number;
  selectedDocCount: number;
  selectedMessageId: string | null;
  inspectorOpen: boolean;
  activeCitationCount: number;
  onOpenMobileSidebar: () => void;
  onToggleInspector: () => void;
  onSendMessage: (query: string) => void;
  onStopStreaming: () => void;
  onSelectCitation: (messageId: string, citationIndex: number) => void;
  onInspectMessage: (messageId: string) => void;
}

const STARTER_PROMPTS = [
  "What is the remote work home office stipend?",
  "Summarize PTO carryover and expiration rules",
  "What are the VPN and password security requirements?",
];

function formatLatency(ms: number | null): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

/**
 * Convert inline `[Source N]` and `[Source 1, Source 2]` / `[Source 1, 2]` tokens
 * into clickable markdown links targeting `#source-N`.
 */
function injectCitationLinks(markdown: string): string {
  return markdown.replace(
    /\[Sources?\s+([\d,\s]+)\](?!\()/gi,
    (_full, numbersStr: string) => {
      const nums = numbersStr
        .split(",")
        .map((part) => part.trim())
        .filter((part) => /^\d+$/.test(part));
      if (nums.length === 0) return _full;
      return nums.map((n) => `[[Source ${n}]](#source-${n})`).join(" ");
    }
  );
}

export function ChatPane({
  sessionTitle,
  messages,
  loadingMessages,
  streaming,
  chatError,
  indexedDocCount,
  selectedDocCount,
  selectedMessageId,
  inspectorOpen,
  activeCitationCount,
  onOpenMobileSidebar,
  onToggleInspector,
  onSendMessage,
  onStopStreaming,
  onSelectCitation,
  onInspectMessage,
}: ChatPaneProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const handleSubmit = () => {
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput("");
    onSendMessage(trimmed);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <section className="flex min-w-0 flex-1 flex-col bg-slate-50">
      {/* Top Bar */}
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 lg:hidden"
            aria-label="Open sidebar"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-slate-900">
              {sessionTitle || "New Policy Conversation"}
            </h2>
          </div>

          <span className="hidden items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 sm:inline-flex">
            <Filter className="h-3 w-3 text-indigo-500" />
            {selectedDocCount > 0
              ? `Scoped to ${selectedDocCount} PDF${selectedDocCount > 1 ? "s" : ""}`
              : `All indexed docs (${indexedDocCount})`}
          </span>
        </div>

        <button
          type="button"
          onClick={onToggleInspector}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
            inspectorOpen
              ? "border-indigo-200 bg-indigo-50 text-indigo-700"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          {inspectorOpen ? (
            <PanelRightClose className="h-4 w-4" />
          ) : (
            <PanelRightOpen className="h-4 w-4" />
          )}
          <span className="hidden sm:inline">Evidence</span>
          {activeCitationCount > 0 && (
            <span className="rounded-full bg-indigo-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
              {activeCitationCount}
            </span>
          )}
        </button>
      </header>

      {/* Scrollable Message Stream */}
      <div className="thin-scrollbar flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-6">
          {loadingMessages ? (
            <div className="flex flex-col items-center justify-center py-20 text-slate-500">
              <Loader2 className="mb-2 h-6 w-6 animate-spin text-indigo-600" />
              <p className="text-xs font-medium">Loading conversation history...</p>
            </div>
          ) : messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-600 text-white shadow-md shadow-indigo-600/20">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <h3 className="text-lg font-semibold text-slate-900">
                Ask your Enterprise Knowledge Base
              </h3>
              <p className="mt-1.5 max-w-md text-sm text-slate-500">
                Answers are strictly grounded in your organization&apos;s indexed PDF
                policies with clickable page-level citations.
              </p>

              {indexedDocCount === 0 && (
                <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
                  Upload and index a policy PDF in the left Knowledge Base panel to
                  get grounded answers.
                </div>
              )}

              <div className="mt-7 grid w-full max-w-2xl gap-2.5 sm:grid-cols-3">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={streaming}
                    onClick={() => onSendMessage(prompt)}
                    className="group flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-3.5 text-left shadow-sm transition hover:border-indigo-300 hover:bg-indigo-50/40 disabled:opacity-50"
                  >
                    <Sparkles className="mb-2 h-4 w-4 text-indigo-500 transition group-hover:scale-110" />
                    <span className="text-xs font-medium leading-snug text-slate-700 group-hover:text-indigo-900">
                      {prompt}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message) => {
              if (message.role === "user") {
                return (
                  <div key={message.id} className="flex justify-end gap-3">
                    <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-3 text-sm leading-relaxed text-white shadow-sm">
                      <p className="whitespace-pre-wrap">{message.content}</p>
                    </div>
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700">
                      <UserIcon className="h-4 w-4" />
                    </div>
                  </div>
                );
              }

              const citations = message.citations ?? [];
              const isSelected = message.id === selectedMessageId;
              const renderedMarkdown = injectCitationLinks(message.content || "");

              return (
                <div key={message.id} className="flex items-start gap-3">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-700 ring-1 ring-indigo-200">
                    <Bot className="h-4 w-4" />
                  </div>

                  <div
                    className={`min-w-0 flex-1 rounded-2xl rounded-tl-sm border bg-white px-4 py-3.5 shadow-sm transition ${
                      isSelected && citations.length > 0
                        ? "border-indigo-200 ring-1 ring-indigo-100"
                        : "border-slate-200"
                    }`}
                  >
                    {message.streaming && !message.content ? (
                      <div className="flex items-center gap-2 py-1 text-xs text-slate-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
                        <span>Retrieving sources &amp; generating grounded answer...</span>
                      </div>
                    ) : (
                      <div className="rag-markdown">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={{
                            a: ({
                              href,
                              children,
                            }: {
                              href?: string;
                              children?: ReactNode;
                            }) => {
                              const match = href?.match(/^#source-(\d+)$/);
                              if (match) {
                                const sourceNum = Number(match[1]);
                                const zeroIdx = sourceNum - 1;
                                const exists = zeroIdx >= 0 && zeroIdx < citations.length;
                                return (
                                  <button
                                    type="button"
                                    disabled={!exists}
                                    onClick={() => {
                                      if (exists) {
                                        onSelectCitation(message.id, zeroIdx);
                                      }
                                    }}
                                    title={
                                      exists
                                        ? `${citations[zeroIdx].filename} (Page ${citations[zeroIdx].page_number})`
                                        : `Source ${sourceNum}`
                                    }
                                    className="mx-0.5 inline-flex items-center rounded-md bg-indigo-50 px-1.5 py-0.5 text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-200 transition hover:bg-indigo-100 disabled:cursor-default disabled:opacity-60"
                                  >
                                    {children}
                                  </button>
                                );
                              }
                              return (
                                <a
                                  href={href}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-indigo-600 underline hover:text-indigo-500"
                                >
                                  {children}
                                </a>
                              );
                            },
                          }}
                        >
                          {renderedMarkdown}
                        </ReactMarkdown>
                        {message.streaming && (
                          <span className="ml-1 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-indigo-500 align-middle" />
                        )}
                      </div>
                    )}

                    {message.error && (
                      <div className="mt-2.5 flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        <span>{message.error}</span>
                      </div>
                    )}

                    {/* Telemetry & Sources Footer */}
                    {!message.streaming && !message.error && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5">
                        <div className="flex flex-wrap items-center gap-2">
                          {message.cached ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                              <Zap className="h-3 w-3" />
                              Redis Cached · {formatLatency(message.latency_ms)}
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700 ring-1 ring-slate-200">
                              <Search className="h-3 w-3 text-indigo-600" />
                              Vector RAG · {formatLatency(message.latency_ms)}
                            </span>
                          )}
                        </div>

                        {citations.length > 0 && (
                          <button
                            type="button"
                            onClick={() => onInspectMessage(message.id)}
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                              isSelected && inspectorOpen
                                ? "bg-indigo-600 text-white"
                                : "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100"
                            }`}
                          >
                            <BookOpen className="h-3 w-3" />
                            <span>
                              {citations.length} source{citations.length > 1 ? "s" : ""}
                            </span>
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {chatError && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" />
              <span>{chatError}</span>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {/* Sticky Composer */}
      <footer className="shrink-0 border-t border-slate-200 bg-white px-4 py-3 sm:px-6">
        <div className="mx-auto max-w-3xl">
          <div className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-500/20">
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question about your organization's policies or documents..."
              className="max-h-36 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-slate-900 placeholder-slate-400 outline-none"
            />
            {streaming ? (
              <button
                type="button"
                onClick={onStopStreaming}
                title="Stop generating"
                className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl bg-rose-600 px-3.5 text-xs font-semibold text-white transition hover:bg-rose-500"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!input.trim()}
                className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Ask</span>
              </button>
            )}
          </div>
          <p className="mt-1.5 text-center text-[11px] text-slate-400">
            Press <kbd className="rounded border border-slate-200 px-1">Enter</kbd> to
            send, <kbd className="rounded border border-slate-200 px-1">Shift+Enter</kbd>{" "}
            for new line
          </p>
        </div>
      </footer>
    </section>
  );
}
