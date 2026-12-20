import { useEffect, useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { createThread, deleteThread, generateSql, execute, listThreadChats, listThreads, summarize } from "../lib/api";
import type { ChatRecord, ChatThread, SummaryMode } from "../lib/types";
import { useSession, useSessionErrorHandler } from "../lib/session";
import { ChatTurn, type Turn } from "../components/ChatTurn";
import { ChatSidebar } from "../components/ChatSidebar";
import { Alert, Button, Spinner } from "../components/ui";

function message(error: unknown): string { return error instanceof Error ? error.message : "Something went wrong."; }
function fromRecord(record: ChatRecord): Turn {
  return { chatId: record.id, question: record.question, createdAt: record.created_at, sql: record.executed_sql ?? record.generated_sql, executedSql: record.executed_sql, status: record.status, error: record.error, rowCount: record.row_count, result: null, summaries: record.summaries, running: false, summarizing: null, notice: null, confirmation: null, analysisOpen: false };
}

function warningFor(sql: string): string | null {
  const statement = sql.trim().replace(/;+\s*$/, "");
  if (/^delete\b/i.test(statement) && !/\bwhere\b/i.test(statement)) return "This DELETE has no WHERE clause and may remove every row in the table.";
  if (/^truncate\b/i.test(statement)) return "TRUNCATE removes every row in a table and cannot be undone.";
  if (/^drop\b/i.test(statement)) return "DROP permanently removes a database object and its data.";
  if (/^rename\b/i.test(statement)) return "RENAME changes a database object's name and can affect existing queries.";
  return null;
}

export function Chat(): JSX.Element | null {
  const { session, markMetadataStale } = useSession();
  const navigate = useNavigate();
  const { threadId: threadParam } = useParams<{ threadId: string }>();
  const handleSessionError = useSessionErrorHandler();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [generating, setGenerating] = useState(false);
  const [deletingThreadId, setDeletingThreadId] = useState<number | null>(null);
  const feed = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const stickToBottom = useRef(true);
  if (!session) return null;
  const threadId = Number(threadParam);
  const load = async (): Promise<void> => {
    setLoading(true); setError(null);
    try {
      const loadedThreads = await listThreads(session.connectionId);
      setThreads(loadedThreads);
      if (!threadParam) {
        const created = await createThread(session.sessionId, session.connectionId);
        navigate(`/chat/${created.id}`, { replace: true });
        return;
      }
      setTurns((await listThreadChats(threadId)).map(fromRecord));
    } catch (caught) { if (!handleSessionError(caught)) setError(message(caught)); } finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, [session.connectionId, threadParam]);
  useEffect(() => { if (stickToBottom.current) feed.current?.scrollTo({ top: feed.current.scrollHeight }); }, [turns, generating]);
  const resizeComposer = (): void => { const element = composer.current; if (!element) return; element.style.height = "auto"; element.style.height = `${Math.min(element.scrollHeight, 144)}px`; };
  const ask = async (): Promise<void> => {
    const text = question.trim(); if (!text || generating) return;
    const temporaryId = -Date.now(); const pending: Turn = { chatId: temporaryId, question: text, createdAt: new Date().toISOString(), sql: "", executedSql: null, status: "generated", error: null, rowCount: null, result: null, summaries: [], running: false, summarizing: null, notice: "Generating SQL…", confirmation: null, analysisOpen: false };
    setTurns((current) => [...current, pending]); setQuestion(""); setGenerating(true);
    try {
      const response = await generateSql(session.sessionId, threadId, text);
      setTurns((current) => current.map((turn) => turn.chatId === temporaryId ? { ...turn, chatId: response.chat_id, sql: response.sql, notice: null } : turn));
      setThreads((current) => current.map((thread) => thread.id === threadId ? { ...thread, title: text.slice(0, 80), updated_at: new Date().toISOString() } : thread));
    } catch (caught) {
      setTurns((current) => current.filter((turn) => turn.chatId !== temporaryId)); setQuestion(text);
      if (!handleSessionError(caught)) setError(message(caught));
    } finally { setGenerating(false); }
  };
  const updateTurn = (chatId: number, update: (turn: Turn) => Turn): void => setTurns((current) => current.map((turn) => turn.chatId === chatId ? update(turn) : turn));
  const run = async (chatId: number, sql: string, confirmed = false): Promise<void> => {
    if (!sql.trim()) return;
    const warning = warningFor(sql);
    if (warning && !confirmed) { updateTurn(chatId, (turn) => ({ ...turn, confirmation: warning })); return; }
    updateTurn(chatId, (turn) => ({ ...turn, running: true, notice: null, confirmation: null }));
    try {
      const response = await execute(session.sessionId, chatId, sql);
      updateTurn(chatId, (turn) => ({ ...turn, sql: response.sql, executedSql: response.sql, status: "executed", error: null, rowCount: response.row_count, result: { columns: response.columns, rows: response.rows, truncated: response.truncated, retried: response.retried }, running: false, notice: response.metadata_stale ? "Schema changed. Return to Connect and extract the database again before generating more SQL." : null }));
      if (response.metadata_stale) {
        markMetadataStale();
        navigate("/connect", { state: { notice: "Schema changed. Extract the database again before generating more SQL." } });
      }
    } catch (caught) {
      if (handleSessionError(caught)) return;
      const status = (caught as { status?: number }).status;
      updateTurn(chatId, (turn) => status === 400 ? { ...turn, status: "error", error: message(caught), running: false } : { ...turn, notice: message(caught), running: false });
    }
  };
  const requestSummary = async (chatId: number, mode: SummaryMode): Promise<void> => {
    updateTurn(chatId, (turn) => ({ ...turn, summarizing: mode, notice: null }));
    try {
      const response = await summarize(session.sessionId, chatId, mode);
      const note = `Based on ${response.rows_analyzed} rows${response.truncated ? " (the result was cut off, so figures cover only those rows)" : ""}`;
      updateTurn(chatId, (turn) => ({ ...turn, summarizing: null, summaries: [...turn.summaries, { id: response.summary_id, kind: response.mode, text: response.text, created_at: new Date().toISOString(), note }] }));
    } catch (caught) {
      if (handleSessionError(caught)) return;
      updateTurn(chatId, (turn) => ({ ...turn, summarizing: null, notice: message(caught) }));
    }
  };
  const removeThread = async (selectedThreadId: number): Promise<void> => {
    if (!window.confirm("Delete this chat and its summaries? This cannot be undone.")) return;
    setDeletingThreadId(selectedThreadId);
    try {
      await deleteThread(session.sessionId, selectedThreadId);
      setThreads((current) => current.filter((thread) => thread.id !== selectedThreadId));
      if (selectedThreadId === threadId) navigate("/chat", { replace: true });
    } catch (caught) {
      if (!handleSessionError(caught)) setError(message(caught));
    } finally { setDeletingThreadId(null); }
  };
  const newChat = async (): Promise<void> => {
    try {
      const created = await createThread(session.sessionId, session.connectionId);
      setThreads((current) => [created, ...current]);
      navigate(`/chat/${created.id}`);
    } catch (caught) { if (!handleSessionError(caught)) setError(message(caught)); }
  };
  const selectThread = (selectedThreadId: number): void => navigate(`/chat/${selectedThreadId}`);
  return <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-7xl flex-col px-4 lg:flex-row lg:gap-5"><ChatSidebar threads={threads} activeId={Number.isFinite(threadId) ? threadId : null} deletingId={deletingThreadId} onSelect={selectThread} onDelete={(id) => void removeThread(id)} onNewChat={() => void newChat()} /><div className="flex min-w-0 flex-1 flex-col"><div ref={feed} onScroll={(event) => { const element = event.currentTarget; stickToBottom.current = element.scrollHeight - element.scrollTop - element.clientHeight < 64; }} className="flex-1 space-y-5 overflow-y-auto py-6">
    {loading ? <div className="py-16 text-center"><Spinner label="Loading chat history…" /></div> : error ? <div className="space-y-3"><Alert>{error}</Alert><Button variant="secondary" onClick={() => void load()}>Retry</Button></div> : turns.length === 0 ? <p className="py-16 text-center text-muted">No questions yet. Ask something about <strong>{session.database}</strong>.</p> : turns.map((turn) => <div id={`chat-${turn.chatId}`} key={turn.chatId}><ChatTurn turn={turn} onRun={(id, sql, confirmed) => void run(id, sql, confirmed)} onSummarize={(id, mode) => void requestSummary(id, mode)} onSqlChange={(id, sql) => updateTurn(id, (turn) => ({ ...turn, sql, confirmation: null }))} onDismissWarning={(id) => updateTurn(id, (turn) => ({ ...turn, confirmation: null }))} onToggleAnalysis={(id) => updateTurn(id, (turn) => ({ ...turn, analysisOpen: !turn.analysisOpen }))} /></div>)}
  </div><div className="sticky bottom-0 border-t border-border bg-bg py-3"><form className="flex items-end gap-2" onSubmit={(event) => { event.preventDefault(); void ask(); }}><textarea ref={composer} value={question} rows={1} placeholder="Ask a question about your data…" onChange={(event) => { setQuestion(event.target.value); resizeComposer(); }} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(); } }} className="max-h-36 min-h-9 flex-1 overflow-auto rounded-md border border-border bg-surface-2 px-3 py-2 outline-none placeholder:text-dim focus:border-accent focus:ring-1 focus:ring-accent" /><Button type="submit" loading={generating} disabled={!question.trim() || !threadParam}><ArrowUp className="size-3.5" />Generate SQL</Button></form>{error && !loading && <Alert className="mt-2">{error}</Alert>}</div></div></div>;
}
