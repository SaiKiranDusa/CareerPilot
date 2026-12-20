export type ModelPreference = "auto" | "gemini" | "qwen";

export type Role = {
  role_id: string;
  title: string;
  corpus_ready: boolean;
  indexed_documents: number;
};

export type Citation = {
  source_id: string;
  title: string;
  section: string;
  excerpt: string;
};

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  attachments?: Attachment[];
  citations?: Citation[];
  model?: string;
};

export type ChatTurnRequest = {
  message: string;
  thread_id?: string;
  role_id: string;
  model_preference: ModelPreference;
};

export type ChatTurnResponse = {
  attachments: Attachment[];
  thread_id: string;
  turn_id: string;
  answer: string;
  intent: string;
  role_id: string;
  model_used: string;
  citations: Citation[];
  needs_clarification: boolean;
};

export type ThreadMessage = {
  role: "user" | "assistant";
  content: string;
  created_at: string;
  metadata: Record<string, unknown>;
};

export type Attachment = { id: string; name: string; locked: boolean };

export type ThreadResponse = {
  attachments: Attachment[];
  thread_id: string;
  title: string;
  messages: ThreadMessage[];
};

export type ChatSummary = {
  thread_id: string;
  title: string;
  updated_at: string;
};
