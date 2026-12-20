import { DocumentChip } from "@/components/chat/Attachments";
import type { ChatMessage } from "@/types/agent";

type Props = {
  messages: ChatMessage[];
  loading: boolean;
  bottomRef: React.RefObject<HTMLDivElement | null>;
};

export function MessageList({ messages, loading, bottomRef }: Props) {
  return (
    <div className="messages">
      {messages.map((message, index) => (
        <article className={`message ${message.role}`} key={`${index}-${message.role}`}>
          {message.role === "assistant" && <div className="assistant-icon">✦</div>}
          <div className="message-body">
            <div className="message-label">
              {message.role === "assistant" ? "CAREERPILOT" : "YOU"}
              {message.role === "assistant" && index === 0 && (
                <span className="document-hint">Ask questions related to your document</span>
              )}
            </div>
            {message.role === "user" && !!message.attachments?.length && (
              <div className="message-files">
                {message.attachments.map((file) => <DocumentChip key={file.id} file={file} />)}
              </div>
            )}
            <p>{message.citations?.some((item) => item.section.startsWith("Page "))
              ? message.content.split(/(\[\d+\])/g).map((part, i) => {
                  const index = /^\[(\d+)\]$/.exec(part);
                  const citation = index && message.citations?.[Number(index[1]) - 1];
                  return citation
                    ? <span className="inline-source" key={i} title={citation.excerpt}>
                        {part} {citation.title} · {citation.section}
                      </span>
                    : part;
                })
              : message.content}</p>
            {message.model && <div className="model-note">Answered by {message.model}</div>}
            {!!message.citations?.length && (
              <details className="sources">
                <summary>Sources · {message.citations.length}</summary>
                {message.citations.map((citation, citationIndex) => (
                  <div
                    className="source"
                    key={`${citation.source_id}-${citationIndex}`}
                  >
                    <strong>
                      [{citationIndex + 1}] {citation.title} / {citation.section}
                    </strong>
                    <p>{citation.excerpt}</p>
                  </div>
                ))}
              </details>
            )}
          </div>
        </article>
      ))}
      {loading && (
        <div className="typing">
          <span />
          <span />
          <span />
          <em>Preparing your answer…</em>
        </div>
      )}
      <div ref={bottomRef} />
    </div>
  );
}
