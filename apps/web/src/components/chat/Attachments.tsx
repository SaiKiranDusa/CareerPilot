"use client";

import { useRef, useState, type RefObject } from "react";

import type { Attachment } from "@/types/agent";

export function AttachmentButton({ disabled, onClick }: { disabled: boolean; onClick: () => void }) {
  return (
    <button className="composer-new attach-button" type="button" aria-label="Attachments"
      title="Attachments" aria-haspopup="dialog" disabled={disabled} onClick={onClick}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="m21 11-9.1 9.1a6 6 0 0 1-8.5-8.5L13 2a4 4 0 0 1 5.7 5.7l-9.6 9.6a2 2 0 0 1-2.8-2.8l8.7-8.7" />
      </svg>
    </button>
  );
}

type ChipProps = {
  file: Attachment;
  disabled?: boolean;
  onDetach?: (id: string) => Promise<void>;
};

export function DocumentChip({ file, disabled, onDetach }: ChipProps) {
  const locked = !!onDetach && file.locked;
  return (
    <div className={locked ? "file-row locked" : "file-row"}
      title={locked ? `${file.name} · Submitted with this chat` : file.name}>
      <svg width="15" height="16" viewBox="0 0 20 22" fill="none" stroke="currentColor"
        strokeWidth="1.5" strokeLinejoin="round" aria-hidden="true">
        <path d="M4 1h8l5 5v15H4zM12 1v6h5M7 11h7M7 15h7" />
      </svg>
      <span>{file.name}</span>
      {onDetach && (
        <button type="button" disabled={disabled || locked} onClick={() => onDetach(file.id)}
          aria-label={locked ? `${file.name} is locked` : `Remove ${file.name}`}>×</button>
      )}
    </div>
  );
}

type Props = {
  dialog: RefObject<HTMLDialogElement | null>;
  attachments: Attachment[];
  upload: (files: File[]) => Promise<void>;
};

export function AttachmentDialog({ dialog, attachments, upload }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function select(next: File[]) {
    setError("");
    if (next.length + files.length + attachments.length > 5) {
      setError("You can attach up to five files per chat.");
    } else if (next.some((file) => !/\.(pdf|docx?|txt)$/i.test(file.name))) {
      setError("Choose PDF, Word or TXT files.");
    } else if (next.some((file) => !file.size || file.size > 10 * 1024 * 1024)) {
      setError("Each file must be nonempty and at most 10 MB.");
    } else {
      const names = [...attachments, ...files, ...next].map((item) => item.name.toLowerCase());
      if (new Set(names).size !== names.length) setError("Each file needs a unique name.");
      else setFiles([...files, ...next]);
    }
  }

  async function submit() {
    setBusy(true);
    setError("");
    try {
      await upload(files);
      dialog.current?.close();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not upload documents.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog className="attachments-dialog" ref={dialog} aria-labelledby="attachment-title"
      onCancel={(event) => { if (busy) event.preventDefault(); }}
      onClose={() => { setFiles([]); setError(""); }}>
      <h2 id="attachment-title">Attach documents</h2>
      <p>Ask Qwen about your files or request a summary. You can remove files until you send a message. After that, they stay with this chat.</p>
      <input ref={input} type="file" hidden multiple accept=".pdf,.doc,.docx,.txt"
        onChange={(event) => {
          select(Array.from(event.target.files ?? []));
          event.target.value = "";
        }} />
      <button className="file-picker" disabled={busy} onClick={() => input.current?.click()}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          if (!busy) select(Array.from(event.dataTransfer.files));
        }}>
        <strong>Choose files or drop them here</strong>
        <span>PDF, DOC, DOCX or TXT · 10 MB per file</span>
        <span>Up to 5 files per chat · 100 pages per file</span>
      </button>
      {files.map((file) => (
        <div className="file-row" key={file.name}>
          <span>{file.name}</span>
          <button disabled={busy} aria-label={`Remove ${file.name}`}
            onClick={() => { setFiles(files.filter((item) => item !== file)); setError(""); }}>×</button>
        </div>
      ))}
      {error && <div role="alert" className="error-banner">{error}</div>}
      <div className="dialog-actions">
        <button disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
        <button className="upload" disabled={busy || !files.length} onClick={submit}>
          {busy ? "Indexing…" : files.length ? `Upload (${files.length})` : "Upload"}
        </button>
      </div>
    </dialog>
  );
}
