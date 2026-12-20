import json
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .config import settings
from .executor import DatabaseError, run_statement
from .extractor import extract_metadata, render_metadata
from .llm import clean_sql, fix_sql, generate_sql, summarize_result
from .prompting import build_schema_context, history_block
from .schemas import (
    ChatResponse, ConnectRequest, ConnectResponse, ConnectionResponse, CreateThreadRequest, DeleteChatRequest, DeleteThreadRequest, ExecuteRequest,
    ExecuteResponse, ExtractRequest, ExtractResponse, GenerateSQLRequest, GenerateSQLResponse, ThreadResponse,
    SummarizeRequest, SummarizeResponse,
)
from .sessions import Session, create_session, get_session, make_engine
from .sql_guard import GuardError, is_select_statement
from .storage import (
    chats_with_summaries, clear_schema_cache, create_chat, create_summary, create_thread, delete_chat, delete_thread, executed_history, get_chat, get_connection,
    get_schema_cache, get_thread, has_metadata, init_db, list_connections, list_threads, mark_chat_error, mark_chat_executed,
    save_schema_cache, upsert_connection, utc_now,
)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


def _session_or_401(session_id: str) -> Session:
    session = get_session(session_id)
    if session is None:
        raise HTTPException(401, "Session not found. Reconnect.")
    return session


def _chat_for_session(chat_id: int, session: Session) -> dict[str, Any]:
    chat = get_chat(chat_id)
    if chat is None or chat["connection_id"] != session.connection_id:
        raise HTTPException(404, "Chat not found.")
    return chat


def _thread_for_session(thread_id: int, session: Session) -> dict[str, Any]:
    thread = get_thread(thread_id)
    if thread is None or thread["connection_id"] != session.connection_id:
        raise HTTPException(404, "Chat not found.")
    return thread


def _changes_schema(sql: str) -> bool:
    return sql.lstrip().lower().startswith(("create", "alter", "truncate", "drop", "rename"))


def _statement_name(sql: str) -> str:
    return sql.lstrip().split(maxsplit=1)[0].upper()


def _statistics(columns: list[str], rows: list[list[Any]]) -> tuple[str, str]:
    frame = pd.DataFrame(rows, columns=columns)
    lines = [f"Total rows analyzed: {len(frame)}"]
    for index, column in enumerate(columns):
        series = frame.iloc[:, index]
        lines.append(f"{column}: null count={int(series.isna().sum())}")
        if pd.api.types.is_numeric_dtype(series):
            lines.append(
                f"  min={series.min()} max={series.max()} mean={series.mean()} sum={series.sum()}"
            )
        else:
            values = series.dropna()
            lines.append(f"  distinct count={int(values.nunique())}")
            top = values.value_counts().head(5)
            if not top.empty:
                lines.append("  top values: " + ", ".join(f"{value!s} ({count})" for value, count in top.items()))
    sample = frame.head(settings.summary_sample_rows).copy()
    for column_index in range(len(sample.columns)):
        sample.iloc[:, column_index] = sample.iloc[:, column_index].map(
            lambda value: value if pd.isna(value) else str(value)[:100]
        )
    return "\n".join(lines), sample.to_csv(index=False)


@app.post("/connect", response_model=ConnectResponse)
def connect(request: ConnectRequest) -> dict[str, Any]:
    engine = make_engine(request.username, request.password, request.host, request.port, request.database)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except DBAPIError as exc:
        engine.dispose()
        raise HTTPException(400, str(exc.orig)) from exc
    connection_id = upsert_connection(request.host, request.port, request.database)
    session_id = create_session(engine, connection_id, request.database)
    return {"session_id": session_id, "connection_id": connection_id, "has_metadata": has_metadata(connection_id)}


@app.get("/connections", response_model=list[ConnectionResponse])
def connections() -> list[dict[str, Any]]:
    return list_connections()


@app.post("/extract", response_model=ExtractResponse)
def extract(request: ExtractRequest) -> dict[str, Any]:
    session = _session_or_401(request.session_id)
    try:
        metadata = extract_metadata(session.engine, session.database)
    except DBAPIError as exc:
        raise HTTPException(400, str(exc.orig)) from exc
    metadata_text = render_metadata(metadata)
    extracted_at = utc_now()
    save_schema_cache(session.connection_id, json.dumps(metadata), metadata_text, extracted_at)
    tables = [table["name"] for table in metadata["tables"]]
    return {"connection_id": session.connection_id, "table_count": len(tables), "tables": tables, "extracted_at": extracted_at}


@app.post("/generate-sql", response_model=GenerateSQLResponse)
def generate(request: GenerateSQLRequest) -> dict[str, Any]:
    session = _session_or_401(request.session_id)
    _thread_for_session(request.thread_id, session)
    cache = get_schema_cache(session.connection_id)
    if cache is None:
        raise HTTPException(400, "Run /extract first.")
    metadata = json.loads(cache["metadata_json"])
    schema_context = build_schema_context(metadata, cache["metadata_text"], request.question)
    history = history_block(executed_history(session.connection_id, settings.history_pairs))
    sql = clean_sql(generate_sql(schema_context, history, request.question))
    chat_id = create_chat(session.connection_id, request.thread_id, request.question, sql)
    return {"chat_id": chat_id, "sql": sql}


@app.post("/execute", response_model=ExecuteResponse)
def execute(request: ExecuteRequest) -> dict[str, Any]:
    session = _session_or_401(request.session_id)
    chat = _chat_for_session(request.chat_id, session)
    retried = False
    sql_that_ran = request.sql
    try:
        columns, rows, truncated, row_count = run_statement(session.engine, sql_that_ran)
    except GuardError as exc:
        mark_chat_error(chat["id"], str(exc))
        raise HTTPException(400, str(exc)) from exc
    except DatabaseError as exc:
        error = str(exc)
        if request.sql.strip() != chat["generated_sql"].strip():
            mark_chat_error(chat["id"], error)
            raise HTTPException(400, error) from exc
        cache = get_schema_cache(session.connection_id)
        if cache is None:
            mark_chat_error(chat["id"], error)
            raise HTTPException(400, error) from exc
        schema_context = build_schema_context(json.loads(cache["metadata_json"]), cache["metadata_text"], chat["question"])
        sql_that_ran = clean_sql(fix_sql(schema_context, chat["question"], request.sql, error))
        retried = True
        try:
            columns, rows, truncated, row_count = run_statement(session.engine, sql_that_ran)
        except (GuardError, DatabaseError) as retry_exc:
            message = str(retry_exc)
            mark_chat_error(chat["id"], message)
            raise HTTPException(400, message) from retry_exc
    metadata_stale = _changes_schema(sql_that_ran)
    if metadata_stale:
        clear_schema_cache(session.connection_id)
    mark_chat_executed(chat["id"], sql_that_ran, row_count)
    return {
        "chat_id": chat["id"], "sql": sql_that_ran, "retried": retried, "columns": columns,
        "rows": rows, "row_count": row_count, "truncated": truncated, "metadata_stale": metadata_stale,
    }


@app.delete("/chats/{chat_id}")
def remove_chat(chat_id: int, request: DeleteChatRequest) -> dict[str, bool]:
    session = _session_or_401(request.session_id)
    _chat_for_session(chat_id, session)
    delete_chat(chat_id)
    return {"deleted": True}


@app.post("/connections/{connection_id}/threads", response_model=ThreadResponse)
def start_thread(connection_id: int, request: CreateThreadRequest) -> dict[str, Any]:
    session = _session_or_401(request.session_id)
    if session.connection_id != connection_id:
        raise HTTPException(404, "Connection not found.")
    return create_thread(connection_id)


@app.get("/connections/{connection_id}/threads", response_model=list[ThreadResponse])
def connection_threads(connection_id: int) -> list[dict[str, Any]]:
    if get_connection(connection_id) is None:
        raise HTTPException(404, "Connection not found.")
    return list_threads(connection_id)


@app.delete("/threads/{thread_id}")
def remove_thread(thread_id: int, request: DeleteThreadRequest) -> dict[str, bool]:
    session = _session_or_401(request.session_id)
    _thread_for_session(thread_id, session)
    delete_thread(thread_id)
    return {"deleted": True}


@app.get("/threads/{thread_id}/chats", response_model=list[ChatResponse])
def thread_chats(thread_id: int) -> list[dict[str, Any]]:
    thread = get_thread(thread_id)
    if thread is None:
        raise HTTPException(404, "Chat not found.")
    return chats_with_summaries(thread["connection_id"], thread_id)


@app.post("/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest) -> dict[str, Any]:
    session = _session_or_401(request.session_id)
    chat = _chat_for_session(request.chat_id, session)
    if chat["executed_sql"] is None:
        raise HTTPException(400, "Execute the query first.")
    try:
        if not is_select_statement(chat["executed_sql"]):
            affected_rows = chat["row_count"] or 0
            text_result = (
                f"The {_statement_name(chat['executed_sql'])} statement completed successfully. "
                f"{affected_rows} row{' was' if affected_rows == 1 else 's were'} affected."
            )
            if request.mode == "analysis":
                text_result += " This operation does not return a result set to chart."
            summary_id = create_summary(chat["id"], request.mode, text_result)
            return {
                "summary_id": summary_id, "mode": request.mode, "text": text_result,
                "rows_analyzed": 0, "truncated": False,
            }
    except GuardError as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        columns, rows, truncated, _ = run_statement(session.engine, chat["executed_sql"])
    except (GuardError, DatabaseError) as exc:
        raise HTTPException(400, str(exc)) from exc
    stats_block, sample_csv = _statistics(columns, rows)
    mode_instruction = (
        "Answer the user's question in plain English in 2-5 sentences."
        if request.mode == "summary"
        else "Describe notable patterns, comparisons, trends and outliers visible in the data as a short bullet list. Do not speculate about causes the data does not show."
    )
    truncated_note = f", the result was cut at {settings.result_row_limit} rows" if truncated else ""
    text_result = summarize_result(
        mode_instruction, chat["question"], chat["executed_sql"], len(rows), truncated_note,
        stats_block, min(len(rows), settings.summary_sample_rows), sample_csv,
    )
    summary_id = create_summary(chat["id"], request.mode, text_result)
    basic_summary = f"The query returned {len(rows)} row{'s' if len(rows) != 1 else ''}."
    return {
        "summary_id": summary_id, "mode": request.mode,
        "text": f"{basic_summary}\n\n{text_result}", "rows_analyzed": len(rows), "truncated": truncated,
    }


@app.get("/connections/{connection_id}/chats", response_model=list[ChatResponse])
def connection_chats(connection_id: int) -> list[dict[str, Any]]:
    if get_connection(connection_id) is None:
        raise HTTPException(404, "Connection not found.")
    return chats_with_summaries(connection_id)
