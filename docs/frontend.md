# Frontend and attachment behavior

[Handbook](README.md) / 03     ·     [Next — backend](backend.md)

## How the page is assembled

The Next.js App Router serves [the empty workspace](../apps/web/src/app/%28chat%29/page.tsx) and [a saved thread](../apps/web/src/app/%28chat%29/%5BthreadId%5D/page.tsx). Both mount the client-side chat workspace. The build uses `output: "standalone"`. The production image copies the standalone bundle and static assets.

| Source | Responsibility |
| --- | --- |
| [ChatWorkspace](../apps/web/src/components/chat/ChatWorkspace.tsx) | Composes history, header, selectors, messages, one dialog and the composer. Resizes the history panel and remembers its width in session storage |
| [useChat](../apps/web/src/hooks/use-chat.ts) | Owns thread identity, messages, attachments, loading, errors, requests and history refresh |
| [ChatInput](../apps/web/src/components/chat/ChatInput.tsx) | Owns draft text. Enter sends, Shift+Enter inserts a line. Summarize sends a preset question only when the draft is empty |
| [Attachments](../apps/web/src/components/chat/Attachments.tsx) | Paperclip, native dialog, multi-file picker, drop target and shared DocumentChip |
| [RoleModelSelector](../apps/web/src/components/chat/RoleModelSelector.tsx) | Displays the currently usable model. Attached files disable both selectors and display Qwen |
| [MessageList](../apps/web/src/components/chat/MessageList.tsx) | Renders the welcome hint, immutable file chips, streamed text, inline coordinates and source excerpts |
| [API client](../apps/web/src/lib/api-client.ts) and [types](../apps/web/src/types/agent.ts) | Centralize fetch, FormData, error details, NDJSON parsing and TypeScript contracts |
| [Styles](../apps/web/src/app/globals.css) | Responsive shell, conversation scroll, file states and mobile history drawer at 760 px |

## A chip has two jobs

The composer displays the **current** set. Each question displays its **historical** set. A filename appearing in both locations is intentional.

| Event | Composer state | Earlier questions |
| --- | --- | --- |
| Choose files | Dialog selection, removable | Unchanged |
| Upload A | A appears with an enabled × | Unchanged |
| Send or summarize | Gray A and disabled × immediately | New question shows A without × |
| Upload B later | A locked and B removable | First question still shows only A |
| Send again | A and B both locked | Second question shows A and B |
| Reopen | API restores the current flags | Each question reads its own `metadata.attachments` |
| New chat | Empty | Previous thread stays in history |

Each attachment has an ID, display name and boolean `locked`. A message chip receives no removal callback, so the button is absent. A locked composer chip renders a native disabled button, has a distinct accessible label and uses muted styling. The API also rejects deletion with HTTP 409.

## Request lifecycle

1. **Select.** The only paperclip is in the composer. The dialog checks the extension, size, total count and duplicate names. React holds `File` objects until Upload. The picker resets its value so a removed file can be selected again.
2. **Create.** Uploading before a question calls `ensureThread("")`. Sending before a thread exists creates one with the question as title seed. `history.replaceState` updates the URL without remounting the in-progress conversation.
3. **Index.** `FormData` uses repeated `files` fields. The browser supplies the multipart boundary. The client only sets JSON content type for string bodies. Indexing completes before the server returns the active attachment set.
4. **Send.** The hook takes a locked copy and renders the user's question immediately. A request ref blocks duplicate submits. A saved final response replaces the optimistic snapshot with the server's version.
5. **Stream.** `TextDecoderStream` decodes UTF-8. One network read can contain partial or multiple JSON lines. The client retains the incomplete suffix, applies `delta` events, then replaces interim text with `done.answer`. This matters when citations are renumbered or a summary reports progress.
6. **Recover.** A saved error remains visible. For an interrupted document request the hook rechecks thread attachments before unlocking anything. Verify the thread before resending if the save outcome is uncertain.

## Editing and testing

Run `npm ci`, then `npm run dev` in `apps/web`. After a change, run `npm run build`. Check keyboard navigation in the dialog, long filenames, mobile history, draft restoration, and both fresh and reopened chips. The [test checklist](operations.md#acceptance-checks) includes API-side rejection. A shared TypeScript shape does not perform runtime validation. Update metadata readers and Python schemas alongside interface changes.
