import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError,
  deleteChatSession,
  deleteDocument,
  getSessionMessages,
  listChatSessions,
  listDocuments,
  streamChat,
  uploadDocument,
} from "../api/client";
import type {
  ChatMessage,
  ChatSession,
  Citation,
  DocumentItem,
  Organization,
  User,
} from "../types/api";
import { ChatPane } from "./ChatPane";
import { EvidenceInspector } from "./EvidenceInspector";
import { Sidebar } from "./Sidebar";

interface WorkspaceProps {
  token: string;
  user: User;
  organization: Organization;
  onSignOut: () => void;
}

const MAX_PDF_SIZE_BYTES = 20 * 1024 * 1024;

export function Workspace({
  token,
  user,
  organization,
  onSignOut,
}: WorkspaceProps) {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  const [loadingMessages, setLoadingMessages] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [highlightedCitationIndex, setHighlightedCitationIndex] = useState<
    number | null
  >(null);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const abortControllerRef = useRef<AbortController | null>(null);

  const handleAuthFailure = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) {
        onSignOut();
        return true;
      }
      return false;
    },
    [onSignOut]
  );

  const refreshSidebarData = useCallback(async () => {
    try {
      const [docs, sess] = await Promise.all([
        listDocuments(token),
        listChatSessions(token),
      ]);
      setDocuments(docs);
      setSessions(sess);
    } catch (err) {
      handleAuthFailure(err);
    }
  }, [token, handleAuthFailure]);

  useEffect(() => {
    void refreshSidebarData();
  }, [refreshSidebarData]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  const handleNewChat = () => {
    abortControllerRef.current?.abort();
    setStreaming(false);
    setActiveSessionId(null);
    setMessages([]);
    setSelectedMessageId(null);
    setHighlightedCitationIndex(null);
    setChatError(null);
    setMobileSidebarOpen(false);
  };

  const handleSelectSession = async (sessionId: string) => {
    if (sessionId === activeSessionId && !loadingMessages) {
      setMobileSidebarOpen(false);
      return;
    }
    abortControllerRef.current?.abort();
    setStreaming(false);
    setChatError(null);
    setActiveSessionId(sessionId);
    setMobileSidebarOpen(false);
    setLoadingMessages(true);

    try {
      const data = await getSessionMessages(token, sessionId);
      setMessages(data.messages);
      const lastWithCitations = [...data.messages]
        .reverse()
        .find((m) => m.role === "assistant" && (m.citations?.length ?? 0) > 0);
      setSelectedMessageId(lastWithCitations?.id ?? null);
      setHighlightedCitationIndex(lastWithCitations ? 0 : null);
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setChatError(
          err instanceof Error ? err.message : "Failed to load chat history."
        );
      }
    } finally {
      setLoadingMessages(false);
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    try {
      await deleteChatSession(token, sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        handleNewChat();
      }
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setChatError(
          err instanceof Error ? err.message : "Failed to delete chat session."
        );
      }
    }
  };

  const handleUploadFile = async (file: File) => {
    setUploadError(null);
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Only PDF (.pdf) files are supported.");
      return;
    }
    if (file.size > MAX_PDF_SIZE_BYTES) {
      setUploadError("PDF exceeds the maximum size of 20 MB.");
      return;
    }

    setUploading(true);
    try {
      const uploaded = await uploadDocument(token, file);
      setDocuments((prev) => [uploaded, ...prev.filter((d) => d.id !== uploaded.id)]);
      if (uploaded.status === "failed" && uploaded.error_message) {
        setUploadError(uploaded.error_message);
      }
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setUploadError(
          err instanceof Error ? err.message : "Failed to upload PDF."
        );
      }
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDocument = async (docId: string) => {
    try {
      await deleteDocument(token, docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      setSelectedDocIds((prev) => prev.filter((id) => id !== docId));
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setUploadError(
          err instanceof Error ? err.message : "Failed to delete document."
        );
      }
    }
  };

  const handleToggleDocSelection = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const handleSendMessage = async (query: string) => {
    setChatError(null);
    const nowIso = new Date().toISOString();
    const userMessageId = `temp-user-${Date.now()}`;
    const assistantMessageId = `temp-assistant-${Date.now()}`;

    const optimisticUser: ChatMessage = {
      id: userMessageId,
      session_id: activeSessionId ?? "pending",
      role: "user",
      content: query,
      citations: null,
      cached: false,
      latency_ms: null,
      created_at: nowIso,
    };

    const optimisticAssistant: ChatMessage = {
      id: assistantMessageId,
      session_id: activeSessionId ?? "pending",
      role: "assistant",
      content: "",
      citations: [],
      cached: false,
      latency_ms: null,
      created_at: nowIso,
      streaming: true,
    };

    setMessages((prev) => [...prev, optimisticUser, optimisticAssistant]);
    setSelectedMessageId(assistantMessageId);
    setHighlightedCitationIndex(null);
    setStreaming(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    let resolvedSessionId = activeSessionId;

    try {
      await streamChat(
        token,
        {
          query,
          session_id: activeSessionId,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
        },
        {
          onCitations: (event) => {
            resolvedSessionId = event.session_id;
            setActiveSessionId(event.session_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMessageId
                  ? {
                      ...m,
                      session_id: event.session_id,
                      citations: event.citations,
                      cached: event.cached,
                    }
                  : m.id === userMessageId
                    ? { ...m, session_id: event.session_id }
                    : m
              )
            );
            if (event.citations.length > 0) {
              setSelectedMessageId(assistantMessageId);
              setHighlightedCitationIndex(0);
              setInspectorOpen(true);
            }
          },
          onToken: (event) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMessageId
                  ? { ...m, content: m.content + event.text }
                  : m
              )
            );
          },
          onDone: (event) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMessageId
                  ? {
                      ...m,
                      id: event.message_id || assistantMessageId,
                      streaming: false,
                      latency_ms: event.latency_ms,
                      cached: event.cached,
                    }
                  : m
              )
            );
            setSelectedMessageId(event.message_id || assistantMessageId);
          },
          onError: (detail) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMessageId
                  ? { ...m, streaming: false, error: detail }
                  : m
              )
            );
          },
        },
        controller.signal
      );

      // Refresh session list so newly created or updated sessions stay ordered in sidebar.
      try {
        const updatedSessions = await listChatSessions(token);
        setSessions(updatedSessions);
      } catch {
        // Non-fatal if session sidebar refresh fails.
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMessageId ? { ...m, streaming: false } : m
          )
        );
      } else if (!handleAuthFailure(err)) {
        const detail =
          err instanceof ApiError
            ? err.detail
            : err instanceof Error
              ? err.message
              : "Failed to generate answer.";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMessageId
              ? { ...m, streaming: false, error: detail }
              : m
          )
        );
        if (resolvedSessionId) {
          setActiveSessionId(resolvedSessionId);
        }
      }
    } finally {
      setStreaming(false);
      abortControllerRef.current = null;
    }
  };

  const handleStopStreaming = () => {
    abortControllerRef.current?.abort();
  };

  const handleSelectCitation = (messageId: string, citationIndex: number) => {
    setSelectedMessageId(messageId);
    setHighlightedCitationIndex(citationIndex);
    setInspectorOpen(true);
  };

  const handleInspectMessage = (messageId: string) => {
    setSelectedMessageId(messageId);
    setHighlightedCitationIndex(0);
    setInspectorOpen(true);
  };

  const activeSession = useMemo(
    () => sessions.find((s) => s.id === activeSessionId) ?? null,
    [sessions, activeSessionId]
  );

  const indexedDocCount = useMemo(
    () => documents.filter((d) => d.status === "indexed").length,
    [documents]
  );

  const activeCitations: Citation[] = useMemo(() => {
    const selected = messages.find((m) => m.id === selectedMessageId);
    if (selected?.citations && selected.citations.length > 0) {
      return selected.citations;
    }
    const lastWithCitations = [...messages]
      .reverse()
      .find((m) => m.role === "assistant" && (m.citations?.length ?? 0) > 0);
    return lastWithCitations?.citations ?? [];
  }, [messages, selectedMessageId]);

  return (
    <div className="relative flex h-screen w-full overflow-hidden bg-slate-100">
      {/* Desktop Left Sidebar */}
      <div className="hidden h-full lg:block">
        <Sidebar
          user={user}
          organization={organization}
          sessions={sessions}
          activeSessionId={activeSessionId}
          documents={documents}
          selectedDocIds={selectedDocIds}
          uploading={uploading}
          uploadError={uploadError}
          onDismissUploadError={() => setUploadError(null)}
          onSignOut={onSignOut}
          onNewChat={handleNewChat}
          onSelectSession={handleSelectSession}
          onDeleteSession={handleDeleteSession}
          onUploadFile={handleUploadFile}
          onToggleDocSelection={handleToggleDocSelection}
          onClearDocSelection={() => setSelectedDocIds([])}
          onDeleteDocument={handleDeleteDocument}
        />
      </div>

      {/* Mobile Sidebar Overlay */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm"
            onClick={() => setMobileSidebarOpen(false)}
          />
          <div className="relative z-50 h-full">
            <Sidebar
              user={user}
              organization={organization}
              sessions={sessions}
              activeSessionId={activeSessionId}
              documents={documents}
              selectedDocIds={selectedDocIds}
              uploading={uploading}
              uploadError={uploadError}
              onDismissUploadError={() => setUploadError(null)}
              onSignOut={onSignOut}
              onNewChat={handleNewChat}
              onSelectSession={handleSelectSession}
              onDeleteSession={handleDeleteSession}
              onUploadFile={handleUploadFile}
              onToggleDocSelection={handleToggleDocSelection}
              onClearDocSelection={() => setSelectedDocIds([])}
              onDeleteDocument={handleDeleteDocument}
              onCloseMobile={() => setMobileSidebarOpen(false)}
            />
          </div>
        </div>
      )}

      {/* Center Grounded Streaming Chat */}
      <ChatPane
        sessionTitle={activeSession?.title ?? null}
        messages={messages}
        loadingMessages={loadingMessages}
        streaming={streaming}
        chatError={chatError}
        indexedDocCount={indexedDocCount}
        selectedDocCount={selectedDocIds.length}
        selectedMessageId={selectedMessageId}
        inspectorOpen={inspectorOpen}
        activeCitationCount={activeCitations.length}
        onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
        onToggleInspector={() => setInspectorOpen((prev) => !prev)}
        onSendMessage={handleSendMessage}
        onStopStreaming={handleStopStreaming}
        onSelectCitation={handleSelectCitation}
        onInspectMessage={handleInspectMessage}
      />

      {/* Right Source Evidence Inspector */}
      {inspectorOpen && (
        <div className="fixed inset-y-0 right-0 z-30 h-full w-full max-w-sm shadow-xl xl:static xl:z-auto xl:w-96 xl:max-w-none xl:shadow-none">
          <EvidenceInspector
            citations={activeCitations}
            highlightedIndex={highlightedCitationIndex}
            onSelectIndex={setHighlightedCitationIndex}
            onClose={() => setInspectorOpen(false)}
          />
        </div>
      )}
    </div>
  );
}
