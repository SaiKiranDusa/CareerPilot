import type {
  Attachment,
  ChatTurnRequest,
  ChatTurnResponse,
  ChatSummary,
  Role,
  ThreadResponse,
} from "@/types/agent";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

async function fetchApi(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(typeof init?.body === "string" ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => undefined);
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? String(body.detail)
        : "The API request failed.";
    throw new Error(detail);
  }
  return response;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetchApi(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

export function uploadAttachments(thread: string, files: File[], signal: AbortSignal) {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  return request<Attachment[]>(`/chat/${encodeURIComponent(thread)}/attachments`, {
    method: "POST", body, signal,
  });
}

export function removeAttachment(thread: string, id: string) {
  return request<void>(`/chat/${encodeURIComponent(thread)}/attachments/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export function getRoles(): Promise<Role[]> {
  return request<Role[]>("/roles");
}

export function sendChatTurn(turn: ChatTurnRequest): Promise<ChatTurnResponse> {
  return request<ChatTurnResponse>("/chat/turns", {
    method: "POST",
    body: JSON.stringify(turn),
  });
}

export function createChat(message: string, signal: AbortSignal): Promise<{ thread_id: string; title: string }> {
  return request("/chat", { method: "POST", body: JSON.stringify({ message }), signal });
}

export function getChats(): Promise<ChatSummary[]> {
  return request<ChatSummary[]>("/chat");
}

export async function sendUserMessage(
  threadId: string,
  turn: ChatTurnRequest,
  signal: AbortSignal,
  onText: (text: string) => void,
): Promise<ChatTurnResponse | { error: string }> {
  const response = await fetchApi(`/chat/${encodeURIComponent(threadId)}/user-message?stream=true`, {
    method: "POST",
    body: JSON.stringify(turn),
    signal,
  });
  if (!response.body) throw new Error("No reply received. Please retry.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (pending + value).split("\n");
      pending = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.error && event.saved) return { error: event.error };
        if (event.error) throw new Error(event.error);
        if (event.delta) onText(event.delta);
        if (event.done) return event.done;
      }
    }
    throw new Error("The reply was interrupted. Please retry.");
  } finally {
    reader.releaseLock();
  }
}

export function deleteChat(threadId: string): Promise<void> {
  return request<void>(`/chat/${encodeURIComponent(threadId)}`, { method: "DELETE" });
}

export function getThread(threadId: string): Promise<ThreadResponse> {
  return request<ThreadResponse>(`/chat/threads/${encodeURIComponent(threadId)}`);
}
