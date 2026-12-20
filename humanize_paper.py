from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


SOURCE = Path(r"C:\Users\gitan\Downloads\NL2SQL_IEEE_Paper.docx")
OUTPUT = Path(r"D:\VIT\SEM-3\Collage_projects\DBMS\Natural_lang2_SQL\NL2SQL_IEEE_Paper_humanized.docx")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# Paragraph indexes in word/document.xml. Tables, equations, figures, code, names,
# references, and all citation markers are deliberately left untouched.
REVISIONS = {
    29: "Abstract—Relational databases often contain information that people need but cannot easily retrieve because querying them requires SQL. This paper presents NL2SQL, a compact web application that lets users ask questions about a MySQL database in plain English. A local language model served through Ollama converts each question into a SQL query, which the user can inspect, edit, and approve before execution. Results are displayed in a table and can be summarized or analyzed in plain English. The application calculates statistics in code, so the model describes the data rather than estimating values. During extraction, the application records a concise description of the database, including tables, keys, value ranges, common values, and sample rows, then reuses it in later prompts. Several safeguards protect the database: a read-only account, a validator that permits only single SELECT statements, a row limit, a query timeout, and user review. Because the model runs locally, database content remains on the machine. We describe the architecture, implementation, and rationale for these choices, then discuss the system’s strengths, limitations, and planned evaluation.",
    32: "Much of the data used by businesses, schools, and hospitals is stored in relational databases. Retrieving an answer usually requires SQL, yet many people who understand the data do not know the language. They must wait for an analyst or export tables to a spreadsheet and work manually. Helping people ask database questions in everyday language has long been a goal of database research [1], [2].",
    33: "Progress has been steady. Neural models first learned to translate questions into queries over single tables [3], and later benchmarks extended the task to multi-table, cross-domain databases [4]. More recently, large language models have shown that carefully designed prompts can produce usable SQL without task-specific training [5]–[7]. Three issues still make these systems difficult to deploy on real databases. First, the strongest results often rely on large hosted models, which may send the schema and sample values to a third party. That is unacceptable for many private datasets. Second, generated SQL can be wrong while still returning plausible-looking rows. Third, executing machine-generated SQL on a live system carries risk, and prompt injection can lead to SQL injection [8].",
    34: "NL2SQL addresses these problems as a practical prototype rather than a benchmark system. Its main design choices are straightforward:",
    40: "The rest of the paper is organized as follows. Section II reviews related work; Section III presents the architecture; and Section IV explains the method. Section V describes the implementation, Section VI the safety design, Section VII the system’s capabilities and limitations, and Section VIII concludes the paper.",
    43: "Natural language interfaces to databases existed well before modern machine learning. Popescu et al. examined which questions a system can translate reliably and found that many practical questions are manageable while others are not [1]. Li and Jagadish developed NaLIR, which asks users to confirm how the system interpreted a question and treats that interaction as part of the design [2]. We take the same approach: the system should not hide its interpretation from the person who asked the question.",
    45: "Seq2SQL generated SQL for single tables using WikiSQL data [3]. Spider raised the difficulty with complex questions spanning multiple tables in previously unseen databases [4]. Rajkumar et al. found that Codex could generate SQL zero-shot when prompts included table definitions and sample rows [5], while Gao et al. examined how prompt layout and examples affect the result [6]. DIN-SQL divides a question into smaller sub-tasks and includes a self-correction step [7]. BIRD uses large, messy real-world databases and still shows a substantial gap between model and human performance [11]. A recent survey covers the area in greater depth [12].",
    46: "Many of the strongest systems depend on very large hosted models. We instead ask what a smaller model running on an ordinary machine can do when the prompt is carefully prepared and the user can inspect the output. We include sample rows in the database description, following [5], and allow one automatic correction attempt after a failed query, following [7].",
    48: "Narechania et al. studied how to help users assess whether a generated query is correct [13]. Their work supports showing the SQL itself rather than only its result. On the safety side, [8] demonstrated that applications built around language models can be manipulated into executing harmful SQL. We therefore do not depend on the model or the prompt to protect the database.",
    51: "Four goals guided the design. Privacy means that the database, schema, and questions remain on the user’s machine. Oversight means that a person can inspect and modify every query before execution. Safety means that a model error cannot damage the data. Usability means that someone without SQL knowledge can move from a question to a readable answer in a few clicks.",
    53: "Figure 1 shows the system structure. A React front end communicates over HTTP with a FastAPI back end. The back end works with the user’s MySQL database, a local Ollama server, and a small SQLite file that stores the application’s history. All three run on one machine. A typical session follows five steps, shown from question to result in Fig. 2.",
    57: "On the Connect page, the user enters the host, port, database name, username, and password. The back end tests the details and opens a session. Credentials remain in memory for the session and are never written to disk. SQLite stores only the host, port, and database name so that the application can list previous connections. Restarting the back end ends active sessions, after which the user connects again.",
    59: "Extraction runs once for each database. The back end reads the table structures and keys, then collects value ranges, common values, and a few sample rows for every table. On large tables, it uses only the first 10,000 rows to keep the process fast, so these statistics are approximate. The resulting plain-text description is stored in SQLite and reused in later prompts. It gives the model information it cannot infer, such as whether a status column contains “Shipped” rather than “S” or which date range is present. If the schema changes, the user must run extraction again because the description is not refreshed automatically.",
    61: "When the user enters a question, the back end builds a prompt from the stored description, earlier questions in the same chat, and the new question. The model returns a SQL query, but the application does not execute it automatically. Including earlier questions allows short follow-ups, such as asking for the same result grouped by month.",
    65: "The SQL appears in an editable box. When the user selects Run query, the back end validates it, executes it with a row cap and timeout, and returns the rows in a table. If execution fails, the back end sends the failed SQL and database error to the model once and requests a corrected version. Limiting this to one attempt prevents a bad query from retrying indefinitely.",
    67: "The user can then request a summary or analysis. The back end calculates statistics from the result in code, and the model turns those statistics into plain-English text. This prevents a common failure in which a language model misstates an average or total. If the row cap truncates the result, the interface makes clear that the summary covers only the returned rows.",
    73: "where M is the local model. The model’s context window is fixed at C tokens, 8192 by default. Because Ollama silently truncates anything longer, the prompt must satisfy",
    75: "A truncated prompt may omit part of the schema without warning. For this reason, extraction produces a compact database summary instead of a complete database dump.",
    77: "Let Qro be the set of single read-only statements: a plain SELECT or a WITH clause that ends in a SELECT. The validator is",
    79: "The application rejects anything outside this set, including INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, GRANT, and input containing more than one statement.",
    81: "Execution returns at most N rows and must complete within T seconds. By default, N = 1000 and T = 30:",
    83: "Here, e denotes an error when one occurs. If an error occurs, the model receives its SQL and the error once and produces a single replacement:",
    85: "The replacement is validated and executed in the same way as any other query. If it also fails, the application shows the error to the user. Algorithm 1 summarizes the full flow.",
    101: "The following hypothetical example illustrates the flow. Consider a sales database with products, orders, and order_items tables. If the user asks for the five products with the highest revenue, the model might return the following query:",
    108: "The user can verify that the query calculates revenue from quantity and price. If revenue should account for discounts, the user can change the query at this stage; that is a business judgment the model cannot make. After execution, selecting Summarize asks the model to describe the result in plain English using statistics already calculated by the back end.",
    111: "The front end uses React and TypeScript, with Tailwind for styling and Vite for the build process. It provides three pages: Landing, Connect, and Chat. The FastAPI [14] back end uses SQLAlchemy [15] to access MySQL [16], LangChain [17] to call the model, and SQLite to store connection history, database descriptions, and chats. The implementation is divided into modules for extraction, prompting, the model client, and query execution. Table I lists the technology stack, and Table II lists the seven back-end routes.",
    164: "The Connect page lists previous connections and accepts details for a new one. After connecting, the user can choose Extract database or Continue to chat if the database has already been extracted. On the Chat page, the user enters a question and selects Generate SQL. The generated SQL appears in an editable box, and Run query displays the returned rows. Summarize and Analyze are available beside the result. Questions, SQL, and summaries are saved for each connection so a chat can be resumed later.",
    166: "The application requires Python 3.11 or later, Node.js 20 or later, a MySQL database, and Ollama. The 7B model download is about 5 GB and needs roughly 8 GB of RAM; a GPU improves generation speed. Before connecting, the user creates the read-only account shown below:",
    170: "The main settings are stored in an environment file and listed in Table III. The back end listens only on 127.0.0.1 and accepts requests from one configured front-end address.",
    199: "A language model may generate a harmful query by mistake or because a user instructs it to do so. We treat all model output as untrusted and place several independent barriers between that output and the data, as shown in Fig. 3. Table IV summarizes them.",
    202: "The outermost layer is the most important. A MySQL account with only the SELECT privilege cannot modify or delete data, regardless of the SQL it receives. The validator is still useful, but text-based checks can have gaps, so it serves as a second line of defense rather than the first. The row cap and timeout prevent legitimate but expensive queries from overwhelming the machine. Human review addresses the most common failure: SQL that is valid but does not answer the user’s question.",
    227: "Because the model runs locally, questions, schema descriptions, and results are not sent to an external service. Saved chat history includes questions, SQL, and summaries, which may reveal details about the underlying data. The SQLite file should therefore be protected in the same way as the data itself. The prototype has no login system and is intended for one user on one machine.",
    230: "NL2SQL is read-only. It accepts SELECT and WITH…SELECT statements and rejects all other SQL. Within this limit, it supports common analytical questions, as shown in Table V: lookups and filters, aggregates, grouping, sorting and top-N queries, joins, date ranges, text search, subqueries and CTEs, and window functions on MySQL 8 or later.",
    254: "Our use of the prototype suggests a pattern expected from a small model. Single-table filters and aggregates are generally reliable. Multi-table joins and nested queries fail more often because the model may guess column names or confuse join conditions. Figure 4 represents these as three rough tiers. It reflects our observations rather than a measured result, which is why user review is especially important for the most complex tier.",
    266: "Table VI compares the main design choices with those of a typical pipeline built around a large hosted model. The middle column describes common practice in general and does not measure any particular system.",
    292: "Most setup issues come from the environment rather than the model. The browser blocks requests when the front end opens at 127.0.0.1 rather than localhost because only one origin is allowed. Generation produces a clear message if Ollama is not running or the model has not been pulled. Asking a question before extraction prompts the user to run extraction first. An incorrect host, port, or privilege results in a refused or denied connection. These are straightforward problems, but new users are likely to encounter them early.",
    294: "Local or hosted model. A 7B model is less capable than the largest hosted models, particularly for joins. We accept that trade-off because the data remains on the machine and the review step can turn many near-misses into small edits instead of silent errors.",
    295: "Manual or automatic execution. Automatically running every query would be faster, but we require a button click because valid SQL can still be wrong, and only the user knows what the question was intended to mean.",
    296: "One retry. Repeated automatic retries can conceal a real problem and waste time on a slow CPU. A single attempt can correct simple mistakes before control returns to the user.",
    297: "Describe once or per question. Reading the database for every question would be slow and repetitive. Saving the description makes each question cheaper, although it can become stale after a schema change.",
    299: "This paper does not report accuracy figures because we have not yet conducted a controlled evaluation. We plan to create questions for each tier in Fig. 4 across several databases, with a reference query for each. We would measure how often the first query returns the same result as the reference, how often a user edit is needed, how often automatic correction succeeds, and how long answers take on CPU and GPU. Two further comparisons would be useful: prompts with and without sample rows, and the 7B model against smaller and larger models.",
    301: "NL2SQL shows that a plain-English interface to a MySQL database can run entirely on a local machine. It keeps users involved by showing SQL before execution and protects the database with safeguards that do not depend on the model behaving correctly. Summary statistics are calculated in code, leaving the model responsible for language rather than arithmetic.",
    302: "The system remains a prototype. Simple questions work best, complex questions need review, and accuracy figures are not yet available. Next steps include the evaluation described above, support for other database engines, authentication, automatic refresh of the database description, and a way to select only relevant tables when a database is too large for the context window.",
}


def paragraph_text(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.iter(W + "t"))


def replace_paragraph_text(paragraph: ET.Element, replacement: str) -> None:
    text_nodes = list(paragraph.iter(W + "t"))
    if not text_nodes:
        raise ValueError("Paragraph has no text nodes")
    text_nodes[0].text = replacement
    text_nodes[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for node in text_nodes[1:]:
        node.text = ""


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    with tempfile.TemporaryDirectory() as tmp_dir:
        unpacked = Path(tmp_dir) / "docx"
        with zipfile.ZipFile(SOURCE) as archive:
            archive.extractall(unpacked)
        document_xml = unpacked / "word" / "document.xml"
        tree = ET.parse(document_xml)
        root = tree.getroot()
        body = root.find(W + "body")
        paragraphs = list(body.iter(W + "p"))
        for index, replacement in REVISIONS.items():
            original = paragraph_text(paragraphs[index])
            if not original.strip():
                raise ValueError(f"Paragraph {index} is unexpectedly empty")
            replace_paragraph_text(paragraphs[index], replacement)
        tree.write(document_xml, encoding="UTF-8", xml_declaration=True)
        with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in unpacked.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(unpacked).as_posix())
    print(f"Wrote {OUTPUT}")
    print(f"Revised {len(REVISIONS)} prose paragraphs.")


if __name__ == "__main__":
    main()
