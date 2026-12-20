"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { createChat, deleteChat, getChats, getRoles, getThread, removeAttachment, sendUserMessage, uploadAttachments } from "@/lib/api-client";
import type { Attachment, ChatMessage, ChatSummary, Citation, ModelPreference, Role } from "@/types/agent";

const welcomeMessage: ChatMessage = {
  role: "assistant",
  content:
    "Welcome to CareerPilot. Pick a role and ask me to explain a concept, walk through an example, or help you build a learning roadmap.",
};

const fallbackRole: Role = {
  role_id: "ai_engineer",
  title: "AI Engineer",
  corpus_ready: true,
  indexed_documents: 1,
};

function readAttachments(value: unknown): Attachment[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item) =>
    item && typeof item.id === "string" && typeof item.name === "string"
  );
}

function readCitations(value: unknown): Citation[] | undefined {
  if (!Array.isArray(value)) return undefined;
  return value.filter(
    (item): item is Citation =>
      typeof item === "object" &&
      item !== null &&
      "source_id" in item &&
      typeof item.source_id === "string" &&
      "title" in item &&
      typeof item.title === "string" &&
      "section" in item &&
      typeof item.section === "string" &&
      "excerpt" in item &&
      typeof item.excerpt === "string",
  );
}

export function useChat(initialThreadId?: string) {
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleId, setRoleId] = useState("ai_engineer");
  const [model, setModel] = useState<ModelPreference>("gemini");
  const [messages, setMessages] = useState<ChatMessage[]>(initialThreadId ? [] : [welcomeMessage]);
  const [threadId, setThreadId] = useState(initialThreadId);
  const [title, setTitle] = useState(initialThreadId ? "" : "New conversation");
  const [loading, setLoading] = useState(Boolean(initialThreadId));
  const [error, setError] = useState("");
  const [threads, setThreads] = useState<ChatSummary[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);
  const requestRef = useRef<AbortController | null>(null);
  const historyVersion = useRef(0);

  const refreshThreads = useCallback(async () => {
    const version = ++historyVersion.current;
    try {
      const list = await getChats();
      if (version !== historyVersion.current) return;
      setThreads(list);
      const active = list.find((item) => item.thread_id === threadId);
      if (active) setTitle(active.title);
    } catch {
      setError("Could not refresh chat history.");
    }
  }, [threadId]);

  useEffect(() => {
    void refreshThreads();
  }, [refreshThreads]);

  useEffect(() => {
    getRoles()
      .then(setRoles)
      .catch(() => setError("API unavailable. Start the FastAPI service to use the tutor."));
    return () => requestRef.current?.abort();
  }, []);

  useEffect(() => {
    if (!initialThreadId) return;
    let active = true;
    getThread(initialThreadId)
      .then((thread) => {
        if (!active) return;
        setTitle(thread.title);
        setAttachments(thread.attachments ?? []);
        const lastRole = thread.messages.at(-1)?.metadata.role_id;
        if (typeof lastRole === "string") setRoleId(lastRole);
        setMessages(!thread.messages.length ? [welcomeMessage] : thread.messages.map((message) => ({
          role: message.role,
          content: message.content,
          model: typeof message.metadata.model_used === "string" ? message.metadata.model_used : undefined,
          attachments: readAttachments(message.metadata.attachments),
          citations: readCitations(message.metadata.citations),
        })));
      })
      .catch((cause) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load this conversation.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [initialThreadId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages, loading]);

  async function ensureThread(text: string, signal: AbortSignal) {
    if (threadId) return threadId;
    const created = await createChat(text, signal);
    ++historyVersion.current;
    setThreadId(created.thread_id);
    setTitle(created.title);
    setThreads((current) => [{ ...created, updated_at: new Date().toISOString() }, ...current]);
    window.history.replaceState(null, "", `/${encodeURIComponent(created.thread_id)}`);
    return created.thread_id;
  }

  async function upload(files: File[]) {
    const controller = new AbortController();
    requestRef.current = controller;
    try {
      const id = await ensureThread("", controller.signal);
      setAttachments(await uploadAttachments(id, files, controller.signal));
      setError("");
    } finally {
      requestRef.current = null;
    }
  }

  async function detach(id: string) {
    if (!threadId || attachments.find((file) => file.id === id)?.locked) return;
    setLoading(true);
    try {
      await removeAttachment(threadId, id);
      setAttachments((current) => current.filter((item) => item.id !== id));
      setError("");
    } catch {
      setError("Could not remove the file. Refresh this chat to check its attachments.");
    } finally {
      setLoading(false);
    }
  }

  async function submit(text: string) {
    if (!text.trim() || loading || requestRef.current) return false;
    const controller = new AbortController();
    requestRef.current = controller;
    const timeout = attachments.length || model !== "gemini" ? 620_000 : 120_000;
    let timer = setTimeout(() => controller.abort(), timeout);
    const before = messages.filter((message) => message !== welcomeMessage);
    const submitted = attachments.map((file) => ({ ...file, locked: true }));
    const question: ChatMessage = { role: "user", content: text, attachments: submitted };
    const withQuestion = [...before, question];
    setAttachments(submitted);
    setError("");
    setMessages(withQuestion);
    setLoading(true);
    try {
      const id = await ensureThread(text, controller.signal);
      let content = "";
      const result = await sendUserMessage(id, {
        message: text, role_id: roleId, model_preference: attachments.length ? "qwen" : model,
      }, controller.signal, (delta) => {
        clearTimeout(timer);
        timer = setTimeout(() => controller.abort(), timeout);
        content += delta;
        setMessages([...withQuestion, { role: "assistant", content }]);
      });
      const saved = "error" in result ? submitted : result.attachments;
      setAttachments(saved);
      setMessages([...before, { ...question, attachments: saved }, "error" in result ? {
        role: "assistant", content: result.error,
      } : {
        role: "assistant", content: result.answer, citations: result.citations, model: result.model_used,
      }]);
      void refreshThreads();
      return true;
    } catch {
      setMessages([...withQuestion, {
        role: "assistant", content: "Sorry something went wrong, please try again.",
      }]);
      // A lost stream may have reached the server. Only unlock after checking its state.
      if (threadId && attachments.length) {
        const thread = await getThread(threadId).catch(() => undefined);
        if (thread) setAttachments(thread.attachments);
      }
      setError("Could not confirm this message was saved. Check the chat before resending.");
      return false;
    } finally {
      clearTimeout(timer);
      requestRef.current = null;
      setLoading(false);
    }
  }

  async function removeThread(id: string) {
    try {
      await deleteChat(id);
      ++historyVersion.current;
      setThreads((current) => current.filter((thread) => thread.thread_id !== id));
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete this chat.");
      return false;
    }
  }

  function resetChat() {
    setThreadId(undefined);
    setAttachments([]);
    setTitle("New conversation");
    setMessages([welcomeMessage]);
    setError("");
  }

  return {
    roles: roles.length ? roles : [fallbackRole],
    roleId, setRoleId, model, setModel, messages, threadId, title,
    attachments, upload, detach,
    loading, error, threads, removeThread, resetChat, submit, bottomRef,
  };
}
