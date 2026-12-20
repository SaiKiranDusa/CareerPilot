import { ChatWorkspace } from "@/components/chat/ChatWorkspace";

type Props = {
  params: Promise<{ threadId: string }>;
};

export default async function ThreadPage({ params }: Props) {
  const { threadId } = await params;
  return <ChatWorkspace key={threadId} threadId={threadId} />;
}
