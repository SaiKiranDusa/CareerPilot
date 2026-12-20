"use client";

import { FormEvent, useState } from "react";

import { AttachmentButton, DocumentChip } from "@/components/chat/Attachments";
import type { Attachment } from "@/types/agent";

type Props = {
  attachments: Attachment[];
  onAttach: () => void;
  onDetach: (id: string) => Promise<void>;
  disabled: boolean;
  error: string;
  onSubmit: (text: string) => Promise<boolean>;
  onNewChat: () => void;
};

export function ChatInput({ attachments, onAttach, onDetach, disabled, error, onSubmit, onNewChat }: Props) {
  const [draft, setDraft] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || disabled) return;
    setDraft("");
    if (!(await onSubmit(text))) setDraft((current) => current || text);
  }

  return (
    <div className="composer-wrap">
      {error && <div className="error-banner" role="alert">{error}</div>}
      <form className="composer" onSubmit={submit}>
        {!!attachments.length && (
          <div className="attached-files">
            {attachments.map((file) => (
              <DocumentChip key={file.id} file={file} disabled={disabled} onDetach={onDetach} />
            ))}
            <button className="summarize" type="button" disabled={disabled || !!draft.trim()}
              onClick={() => onSubmit("Summarize the attached documents.")}>Summarize</button>
          </div>
        )}
        <textarea
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
          placeholder={attachments.length ? "Ask a question about your documents…" : "Ask about a concept, code, or career roadmap…"}
          maxLength={12000}
          rows={2}
          aria-label="Your question"
        />
        <div className="composer-footer">
          <button
            type="button"
            className="composer-new"
            aria-label="New chat"
            title="New chat"
            disabled={disabled}
            onClick={() => { setDraft(""); onNewChat(); }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M8 19 3 22V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3Z" />
              <path d="M12 7v8M8 11h8" />
            </svg>
          </button>
          <AttachmentButton disabled={disabled} onClick={onAttach} />
          <span>Enter to send · Shift + Enter for a new line</span>
          <button
            type="submit"
            disabled={!draft.trim() || disabled}
            aria-label="Send message"
          >
            ↑
          </button>
        </div>
      </form>
      <p className="disclaimer">
        CareerPilot can make mistakes. Check important details against the cited sources.
      </p>
    </div>
  );
}
