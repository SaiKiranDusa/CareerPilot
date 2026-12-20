"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { AttachmentDialog } from "@/components/chat/Attachments";
import { ChatInput } from "@/components/chat/ChatInput";
import { MessageList } from "@/components/chat/MessageList";
import { RoleModelSelector } from "@/components/chat/RoleModelSelector";
import { useChat } from "@/hooks/use-chat";

const minSidebar = 210;
const defaultSidebar = 270;

export function ChatWorkspace({ threadId }: { threadId?: string }) {
  const chat = useChat(threadId);
  const dialog = useRef<HTMLDialogElement>(null);
  const openAttachments = () => {
    setHistoryOpen(false);
    dialog.current?.showModal();
  };
  const router = useRouter();
  const [draftKey, setDraftKey] = useState(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(defaultSidebar);
  const [maxSidebar, setMaxSidebar] = useState(defaultSidebar);
  const dragOffset = useRef(0);

  useEffect(() => {
    const updateLimit = () => setMaxSidebar(Math.floor(document.documentElement.clientWidth / 2));
    updateLimit();
    const savedWidth = Number(sessionStorage.getItem("sidebarWidth"));
    if (savedWidth >= minSidebar) setSidebarWidth(savedWidth);
    window.addEventListener("resize", updateLimit);
    return () => window.removeEventListener("resize", updateLimit);
  }, []);

  const width = Math.min(sidebarWidth, maxSidebar);

  function resizeSidebar(pixels: number, remember = true) {
    const next = Math.max(minSidebar, Math.min(maxSidebar, Math.round(pixels)));
    setSidebarWidth(next);
    if (remember) sessionStorage.setItem("sidebarWidth", String(next));
  }

  function newChat(replace = false) {
    setHistoryOpen(false);
    chat.resetChat();
    setDraftKey((key) => key + 1);
    if (replace) router.replace("/");
    else router.push("/");
  }

  return (
    <main className="shell">
      {historyOpen && (
        <button className="history-backdrop" aria-label="Close history" onClick={() => setHistoryOpen(false)} />
      )}
      <aside className={historyOpen ? "sidebar open" : "sidebar"} id="history"
        style={{ flexBasis: width }}>
        <div
          className="sidebar-divider"
          role="separator"
          aria-label="Resize chat history"
          aria-orientation="vertical"
          aria-controls="history"
          aria-valuemin={minSidebar}
          aria-valuemax={maxSidebar}
          aria-valuenow={width}
          tabIndex={0}
          onPointerDown={(event) => {
            if (event.button !== 0) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            dragOffset.current = width - event.clientX;
          }}
          onPointerMove={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId)) {
              resizeSidebar(event.clientX + dragOffset.current, false);
            }
          }}
          onPointerUp={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId)) {
              resizeSidebar(event.clientX + dragOffset.current);
            }
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowLeft") resizeSidebar(width - 16);
            else if (event.key === "ArrowRight") resizeSidebar(width + 16);
            else if (event.key === "Home") resizeSidebar(minSidebar);
            else if (event.key === "End") resizeSidebar(maxSidebar);
            else return;
            event.preventDefault();
          }}
          onDoubleClick={() => resizeSidebar(defaultSidebar)}
        />
        <div className="brand">
          <span className="brand-mark">C</span>
          <span>careerpilot</span>
          <button className="history-toggle" onClick={() => setHistoryOpen(false)}>Close</button>
        </div>
        <div className="sidebar-label">YOUR WORKSPACE</div>
        <button className="nav-item active" disabled={chat.loading} onClick={() => newChat()}>
          <span>✦</span> Learning tutor
        </button>
        <button className="new-chat" disabled={chat.loading} onClick={() => newChat()}>+ New chat</button>
        <div className="sidebar-label chat-history-label">CHAT HISTORY</div>
        <div className="chat-history">
          {chat.threads.map((thread) => (
            <div className="history-row" key={thread.thread_id}>
              <button
                className={thread.thread_id === chat.threadId ? "history-item selected" : "history-item"}
                disabled={chat.loading || thread.thread_id === chat.threadId}
                aria-current={thread.thread_id === chat.threadId ? "page" : undefined}
                onClick={() => {
                  setHistoryOpen(false);
                  router.push(`/${encodeURIComponent(thread.thread_id)}`);
                }}
                title={thread.title}
              >
                {thread.title}
              </button>
              <button
                className="delete-chat"
                disabled={chat.loading && thread.thread_id === chat.threadId}
                aria-label={`Delete ${thread.title}`}
                title="Delete chat"
                onClick={async () => {
                  const removed = await chat.removeThread(thread.thread_id);
                  if (removed && thread.thread_id === chat.threadId) newChat(true);
                }}
              >
                ×
              </button>
            </div>
          ))}
        </div>
        <button className="nav-item muted" title="Planned for a later phase">
          <span>⌕</span> Job search <small>SOON</small>
        </button>
        <button className="nav-item muted" title="Planned for a later phase">
          <span>▤</span> Resume studio <small>SOON</small>
        </button>
        <div className="sidebar-bottom">
          <div className="avatar">G</div>
          <div>
            <strong>Guest workspace</strong>
            <small>Local prototype</small>
          </div>
        </div>
      </aside>

      <section className="main-panel">
        <header className="topbar">
          <div className="tutor-intro">
            <button className="history-toggle" aria-controls="history" aria-expanded={historyOpen}
              onClick={() => setHistoryOpen(true)}>☰ History</button>
            <span className="eyebrow">✦ Learning tutor</span>
            <h1>Build real understanding, one concept at a time.</h1>
            <p>{chat.attachments.length
              ? "Qwen uses the files in this chat. Start a new chat to learn without them."
              : "Ask about your role or attach documents for summaries and cited answers."}</p>
          </div>
          <RoleModelSelector
            documents={!!chat.attachments.length}
            roles={chat.roles}
            roleId={chat.roleId}
            model={chat.model}
            onRoleChange={chat.setRoleId}
            onModelChange={chat.setModel}
          />
        </header>

        <h2 className="chat-title" title={chat.title}>{chat.title}</h2>
        <div className="conversation">
          <MessageList
            messages={chat.messages}
            loading={chat.loading && chat.messages.at(-1)?.role === "user"}
            bottomRef={chat.bottomRef}
          />
        </div>
        <AttachmentDialog dialog={dialog} attachments={chat.attachments} upload={chat.upload} />
        <ChatInput
          attachments={chat.attachments}
          onAttach={openAttachments}
          onDetach={chat.detach}
          key={draftKey}
          disabled={chat.loading}
          error={chat.error}
          onNewChat={() => newChat()}
          onSubmit={chat.submit}
        />
      </section>
    </main>
  );
}
