import type { Turn } from "./ChatTurn";

function shortQuestion(question: string): string {
  return question.length > 38 ? `${question.slice(0, 38)}…` : question;
}

export function ChatSidebar({ turns, activeId, onSelect }: { turns: Turn[]; activeId: number | null; onSelect: (chatId: number) => void }): JSX.Element {
  return <aside className="border-b border-border pb-3 lg:sticky lg:top-12 lg:h-[calc(100vh-3rem)] lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-b-0 lg:border-r lg:py-5 lg:pr-3">
    <div className="mb-2 px-1 text-[10px] font-medium uppercase tracking-wider text-dim">Chat history</div>
    <div className="flex gap-1 overflow-x-auto lg:block lg:space-y-1">{turns.length === 0 ? <p className="px-1 text-xs text-muted">No chats yet.</p> : turns.map((turn) => <button key={turn.chatId} onClick={() => onSelect(turn.chatId)} className={`min-w-44 rounded-md px-2 py-2 text-left transition-colors lg:block lg:w-full ${activeId === turn.chatId ? "bg-surface-2 text-fg" : "text-muted hover:bg-surface hover:text-fg"}`}><div className="truncate text-xs">{shortQuestion(turn.question)}</div><div className="mt-1 text-[10px] text-dim">{new Date(turn.createdAt).toLocaleDateString()}</div></button>)}</div>
  </aside>;
}
