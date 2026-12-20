import type { ChatThread } from "../lib/types";
import { Plus, Trash2 } from "lucide-react";
import { Button } from "./ui";

function shortQuestion(question: string): string {
  return question.length > 38 ? `${question.slice(0, 38)}…` : question;
}

export function ChatSidebar({ threads, activeId, deletingId, onSelect, onDelete, onNewChat }: { threads: ChatThread[]; activeId: number | null; deletingId: number | null; onSelect: (threadId: number) => void; onDelete: (threadId: number) => void; onNewChat: () => void }): JSX.Element {
  return <aside className="border-b border-border pb-3 lg:sticky lg:top-12 lg:h-[calc(100vh-3rem)] lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-b-0 lg:border-r lg:py-5 lg:pr-3">
    <div className="mb-2 flex items-center justify-between px-1"><span className="text-[10px] font-medium uppercase tracking-wider text-dim">Chat history</span><Button variant="secondary" className="h-7 px-2" onClick={onNewChat}><Plus className="size-3" />New chat</Button></div>
    <div className="flex gap-1 overflow-x-auto lg:block lg:space-y-1">{threads.length === 0 ? <p className="px-1 text-xs text-muted">No chats yet.</p> : threads.map((thread) => <div key={thread.id} className={`group flex min-w-44 items-center rounded-md transition-colors lg:w-full ${activeId === thread.id ? "bg-surface-2" : "hover:bg-surface"}`}><button onClick={() => onSelect(thread.id)} className={`min-w-0 flex-1 px-2 py-2 text-left ${activeId === thread.id ? "text-fg" : "text-muted hover:text-fg"}`}><div className="truncate text-xs">{shortQuestion(thread.title)}</div><div className="mt-1 text-[10px] text-dim">{new Date(thread.updated_at).toLocaleDateString()}</div></button><button title="Delete chat" aria-label={`Delete ${shortQuestion(thread.title)}`} disabled={deletingId === thread.id} onClick={() => onDelete(thread.id)} className="mr-1 rounded p-1.5 text-dim opacity-100 hover:bg-danger/10 hover:text-danger disabled:opacity-50 lg:opacity-0 lg:group-hover:opacity-100"><Trash2 className="size-3.5" /></button></div>)}</div>
  </aside>;
}
