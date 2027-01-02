# Document Copilot checks

Run these commands from the project root unless a section says to change directories. Local `.env` files are ignored by Git; never paste their secret values into commands or commit them.

## Backend environment and imports

```bash
cd backend
uv sync --locked
uv run python --version
uv run python -c 'from app.main import app; from app.config import settings; print(app.title, settings.gemini_embedding_dimensions)'
uv run ruff check app alembic/env.py alembic/versions
```

The project interpreter is Python 3.12. VS Code should select `backend/.venv/bin/python`.

## Database and Alembic

Check which revision is applied:

```bash
cd backend
uv run alembic current
uv run alembic heads
```

The current Supabase database should report `d2e4b7a9c1f3 (head)`. Compare the live schema with SQLAlchemy metadata:

```bash
uv run alembic check
```

Expected result: `No new upgrade operations detected.` If `current` is behind `heads`, apply pending migrations with:

```bash
uv run alembic upgrade head
```

Check that the application tables exist without printing connection details:

```bash
uv run python - <<'PY'
from sqlalchemy import text
from app.database.session import engine

with engine.connect() as connection:
    tables = connection.execute(text("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_name IN (
              'users', 'source_documents', 'document_chunks', 'document_tables',
              'chat_threads', 'chat_messages', 'message_citations'
          )
        ORDER BY table_name
    """)).scalars().all()

print("\n".join(tables))
PY
```

## Filing conversion and source document loading

From the repository root, convert every filing in `data/downloads/manifest.json` with Docling. The generated Markdown files keep the same year folders and filing names, and `data/markdown/manifest.json` maps each filing to its Markdown path:

```bash
cd backend
uv run python ../data/convert_to_markdown.py
```

Load those Markdown files and their SEC metadata into the `source_documents` table:

```bash
uv run python -m ingest.load_source_documents
```

Both operations are safe to rerun. Markdown conversion skips existing files; the loader skips rows with an accession number already in the database. Verify the loaded count and coverage by ticker:

```bash
uv run python - <<'PY'
from sqlalchemy import func, select

from app.database.models import SourceDocument
from app.database.session import SessionLocal

with SessionLocal() as session:
    total = session.scalar(select(func.count()).select_from(SourceDocument))
    by_ticker = session.execute(
        select(SourceDocument.ticker, func.count())
        .group_by(SourceDocument.ticker)
        .order_by(SourceDocument.ticker)
    ).all()

print(f"source_documents total: {total}")
for ticker, count in by_ticker:
    print(f"{ticker}: {count}")
PY
```

For this sample corpus, expect 25 total documents and 5 for each ticker. This step stores source metadata and Markdown content only; chunk creation and Gemini embeddings are a separate ingestion step.

## Chunking, Gemini embeddings, and vector storage

The chunker reparses each local SEC HTML file using `html_local_path` in the Markdown manifest. It retains the HTML print-page breaks and SEC `Item` headings. Docling's `HybridChunker` applies token-aware splitting to the hierarchical document structure; `HierarchicalChunker` is also available for layout-only inspection. Chunks are limited to a conservative 1,536 UTF-8-byte bound, below the 2,048-token input limit for `gemini-embedding-001`. Gemini embeddings use `RETRIEVAL_DOCUMENT` and 1,536 dimensions to match the `document_chunks.embedding` pgvector column.

Inspect the first chunk without calling Gemini or writing to Supabase:

```bash
cd backend
uv run python -m ingest.chunk_and_embed \
  --accession 0000320193-25-000079 \
  --chunk-index 6 \
  --dry-run
```

Write the one-chunk smoke result, or continue the rest of a filing after a partial run:

```bash
uv run python -m ingest.chunk_and_embed \
  --accession 0000320193-25-000079 \
  --chunk-index 6
```

Run all filings after the smoke result is reviewed:

```bash
uv run python -m ingest.chunk_and_embed --all
```

The loader skips chunk indexes that already exist, so a later full run fills in the rest. `--force` deletes existing chunks and their citations for the selected filing(s) before rebuilding; use it only when intentionally replacing an ingestion.

Full ingestion also extracts SEC/iXBRL financial tables into `document_tables` and adds row-level table chunks for retrieval. The one-chunk/selected-chunk inspection commands do not append normalized tables. Existing filings need a later full ingestion run to add these rows; existing chunk indexes are skipped, but Gemini quota still applies to missing chunks.

The embedding client spaces requests to stay below 100 calls per minute and retries Gemini `429 RESOURCE_EXHAUSTED` responses using Google's `RetryInfo` delay (up to 8 retries). If a run still stops, wait for the delay in the error and rerun `--all`; previously committed chunks are skipped. Check [AI Studio rate limits](https://aistudio.google.com/rate-limit) if errors continue, since quotas are per project and can also include per-day limits.

Verify stored chunk metadata and vector width without printing document content:

```bash
uv run python - <<'PY'
from sqlalchemy import select, text

from app.database.models import DocumentChunk, SourceDocument
from app.database.session import SessionLocal

query = (
    select(
        SourceDocument.ticker,
        SourceDocument.fiscal_year,
        DocumentChunk.chunk_index,
        DocumentChunk.page,
        DocumentChunk.section,
        DocumentChunk.token_count,
        text("vector_dims(document_chunks.embedding)").label("dimensions"),
    )
    .join(DocumentChunk, DocumentChunk.document_id == SourceDocument.id)
    .order_by(SourceDocument.ticker, SourceDocument.fiscal_year, DocumentChunk.chunk_index)
)
with SessionLocal() as session:
    for row in session.execute(query):
        print(row)
PY
```

## Backend API and bearer authentication

Start the API from `backend/`:

```bash
cd backend
uv run uvicorn app.main:app --reload
```

This starts Uvicorn (spelled `uvicorn`) with automatic reload enabled. Keep it running in this terminal. In a second terminal, start the frontend:

```bash
cd frontend
pnpm dev
```

Open the printed Vite URL, normally `http://localhost:5173`. Check the API health endpoint and that protected routes reject requests without a token:

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/auth/me
curl -i -X POST http://localhost:8000/chat/turn \
  -H 'Content-Type: application/json' \
  -d '{"message":"How did Apple describe Services?"}'
```

The browser uses the SSE route `POST /chat/stream`. To inspect its event stream with curl, append `-N` (and include a valid bearer token):

```bash
curl -N -X POST http://localhost:8000/chat/stream \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"How did Apple describe Services?"}'
```

`/health` should return `200`; `/auth/me` and `/chat/turn` should return `401` without a bearer token. After signing in with an approved Supabase Auth account, an authorized `/auth/me` request should return that account's id and email:

```bash
curl -i \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  http://localhost:8000/auth/me
```

Set `SUPABASE_ACCESS_TOKEN` only in your local shell. Do not commit it. The authenticated chat request uses Gemini hybrid retrieval and returns a grounded answer with citation metadata. The first request creates a persisted thread; later requests can continue it by passing the returned `thread_id`:

```bash
curl -i -X POST http://localhost:8000/chat/turn \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"How did Apple describe Services?"}'
```

## Grounded chat response

The chat response contains `message`, `thread_id`, `citations`, and `insufficient_evidence`. Each citation has an inline `[n]` index, source chunk ID, filing metadata, and a verbatim excerpt. The backend checks markers, retrieved chunk IDs, exact excerpts, and asks Gemini to verify each cited claim against its source passage. It retries once when validation fails; if it cannot verify the second response, it returns HTTP 502. Supported answers require an additional Gemini validation request. An empty or unrelated corpus query returns an insufficient-evidence answer without citations.

## Hybrid retrieval and grounded answers

Retrieval embeds each question with Gemini `RETRIEVAL_QUERY` at 1,536 dimensions, runs pgvector cosine search and PostgreSQL full-text search, then fuses the ranked lists with reciprocal rank fusion. The lexical rank is PostgreSQL `ts_rank_cd` over the generated `search_vector`; PostgreSQL BM25 is not installed in this database.

Run a retrieval smoke query (needs Gemini credentials and stored chunk embeddings):

```bash
cd backend
uv run python -m scripts.smoke_retrieval
```

Run the Gemini answer and citation-contract smoke check:

```bash
uv run python -m scripts.smoke_assistant
```

Both scripts use an AAPL 10-K question. The assistant smoke exits nonzero if the response has missing citation markers, references a chunk outside retrieved results, or provides an excerpt that is not an exact substring of its cited chunk. Edit the query and filters in the script to ask a different question. Neither script changes database rows.

The authenticated chat API persists user and assistant messages, source citations, and thread ownership in the existing chat tables. Continue a thread by sending its `thread_id` in a later request. Each inline citation marker in the frontend opens a source drawer with the saved excerpt, full cited chunk, adjacent chunks, filing metadata, and a link to the SEC filing.

Check the source-context endpoint using a chunk ID from a chat response:

```bash
curl -i -G "http://localhost:8000/chat/citations/$CHUNK_ID/context" \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  --data-urlencode 'radius=1'
```

Manual trust UI check: sign in, ask a question, then click each `[n]` marker in the answer. Confirm the drawer highlights the cited excerpt, shows its full passage and neighboring filing chunks, and opens the SEC filing link in a new tab. Close with Escape or the close button, then open a different citation and verify the drawer refreshes to that chunk.

## Frontend build and lint

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm lint
pnpm build
pnpm dev
```

Open the local Vite URL printed by `pnpm dev` (normally `http://localhost:5173`).

## Auth flow in the browser

Supabase is configured for invite-only accounts: **Allow new users to sign up** is disabled, and **Confirm email** is disabled. Create approved accounts in Supabase or through a trusted server-side admin process.

1. Open `/chats` while signed out; it should redirect to `/login`.
2. Open `/signup`; it should end up at `/login` and show no public signup form.
3. Sign in with an approved Supabase user; `/chats` should load.
4. Sign out; opening `/chats` should redirect to `/login` again.
5. Confirm the backend rejects `/auth/me` without a token and accepts it with that user's valid token.
6. Submit a prompt on `/chats`; it calls the protected `/chat/stream` endpoint, shows retrieval/grounding progress, then progressively displays the verified Gemini answer and source citations. Follow-up prompts use the returned thread id.
7. Refresh the page and confirm the saved conversation appears under Recent chats. Open it and confirm prior turns and clickable citations return.

A live email signup/confirmation test is not part of this setup because public signup and email confirmation are disabled.

## Current check results

- Docling converted all 25 manifest filings into `data/markdown/{2021..2025}/`; all 25 Markdown paths were present.
- The source-document loader inserted 25 rows. A database query confirmed 25 total rows: 5 each for AAPL, AMZN, GOOGL, MSFT, and NVDA.
- A one-chunk AAPL 2025 smoke run generated a Gemini vector and wrote one row (chunk index `6`). Supabase verification returned printed page `1`, section `Item 1. Business`, nonempty chunk text, and `vector_dims(embedding) = 1536`.
- Ruff and Python compilation passed for the ingestion scripts.
- Docling warns that it converted these iXBRL filings as HTML without processing XBRL facts. The filing HTML text and rendered tables are present in the Markdown export.
- Backend Ruff passed. An in-process ASGI smoke check returned `200` for `/health`, `401` for `/auth/me` without a token, and `401` for `/chat/turn` without a token. (Historical result, before retrieval and Gemini were connected.)
- Frontend `pnpm lint` and `pnpm build` passed after the chat shell changes. Vite reports a bundle-size advisory (about 528 kB minified); it does not fail the build.
- Backend Ruff and compilation pass; the SEC/iXBRL normalization checks and chat-thread ownership/list/stream route checks pass (10 tests total).
- Frontend lint and production build pass. Vite reports a non-blocking bundle-size advisory.
- The local database was not reingested after adding table normalization. Existing chunks remain available; a later full `--all` run adds missing table rows and structured table records.
- The live retrieval and assistant smoke commands above were not run during this implementation because they call the Gemini API and Supabase; run them when you want to spend API quota and verify against the current database.
