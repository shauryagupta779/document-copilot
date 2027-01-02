# Document Copilot Architecture

Document Copilot is an internal SEC filing research assistant. Its central contract is that answers use retrieved filing passages, cite each factual claim, and let an analyst inspect the underlying source.

## Current architecture

~~~mermaid
flowchart LR
    analyst[Analyst browser] -->|Supabase session| auth[Supabase Auth]
    analyst -->|authenticated SSE chat request| api[FastAPI]
    api -->|verify token| auth
    api -->|query embedding| gemini[Google Gemini]
    api -->|vector + full text search| db[(Supabase Postgres)]
    api -->|grounded answer + citation check| gemini
    api -->|threads, messages, citations| db
    analyst -->|open cited source| api
    api -->|chunk + neighbor context| db
    ingest[Docling ingestion] -->|source documents, chunks, vectors| db
    ingest -->|document/query embeddings| gemini
~~~

The browser uses React, TypeScript, Vite, Tailwind, and Supabase Auth. FastAPI verifies the bearer token before chat, history, or source-context operations. Gemini is used for chat generation, citation grounding checks, and 1,536-dimensional retrieval query embeddings. Supabase Postgres stores documents, chunks, vectors, users, threads, messages, and citations.

## Request and source flow

1. The frontend signs the analyst in with Supabase Auth and sends the session token through the shared API client.
2. FastAPI verifies the token and gets the current Supabase user.
3. A new question is embedded with Gemini using the retrieval-query task.
4. FastAPI runs pgvector cosine search and PostgreSQL full-text search, then combines their rankings with reciprocal rank fusion.
5. Gemini receives the question and retrieved filing passages and returns a structured answer with citations; the API streams progress and answer text to the browser over SSE.
6. The backend verifies citation indexes, retrieved chunk IDs, verbatim excerpts, and claim support. Invalid output gets one repair attempt and is rejected if it still fails validation.
7. The user turn, assistant answer, and normalized citations are saved in the user's thread.
8. Inline citation markers open the authenticated citation-context endpoint. It returns the cited chunk, adjacent chunks, optional normalized table, filing metadata, and the SEC source URL.

## API routes

| Route | Purpose |
| --- | --- |
| GET /health | API health |
| GET /auth/me | Current authenticated user |
| POST /chat/turn | Retrieve, answer, validate, and persist one turn |
| GET /chat/threads | List the current user's saved conversations |
| GET /chat/threads/{thread_id} | Load an owned conversation and its citations |
| DELETE /chat/threads/{thread_id} | Delete an owned conversation |
| GET /chat/citations/{chunk_id}/context | Load a cited source passage and nearby chunks |

All chat routes require a valid bearer token. Thread reads and writes include the authenticated user ID in their database query. A request for an unowned or missing thread returns 404 before retrieval or Gemini work begins.

## Data model

- users: local application identity keyed by the Supabase Auth UUID.
- chat_threads: user-owned title and timestamps.
- chat_messages: ordered user and assistant turns.
- message_citations: normalized citation index, chunk foreign key, source excerpt, and filing metadata.
- source_documents: SEC filing metadata, URL, and local Markdown content.
- document_chunks: source text, page, section, Gemini embedding, and generated PostgreSQL search vector.
- document_tables: normalized SEC/iXBRL financial tables written by full ingestion runs.

SQLAlchemy models and Alembic migrations are the schema source of truth. Do not alter Supabase tables manually.

## Retrieval

Hybrid search runs two independent candidate searches:

- Semantic: pgvector cosine distance over the 1,536-dimensional Gemini vectors.
- Lexical: PostgreSQL full-text search over the generated English search_vector, ranked with ts_rank_cd.

The application fuses the ranked chunk IDs with reciprocal rank fusion and hydrates the hits with filing metadata. The lexical path is PostgreSQL full-text ranking, not BM25; a BM25 extension is not installed.

## Grounding and citations

The answer schema is a typed object containing answer text, citation records, and an insufficient-evidence flag. Citation indexes in the answer must match the citation list. Each citation must refer to a chunk retrieved for that turn, and its excerpt must be a verbatim substring of that chunk. A separate Gemini grounding check judges whether each cited passage supports the answer claims. Validation fails closed if the check errors or returns incomplete decisions.

The frontend renders inline markers as buttons. Opening one shows the original excerpt, full anchor chunk, neighboring context, and link to the filing at SEC EDGAR. Context loading errors keep the saved citation excerpt visible.

## Ingestion

The ingestion scripts follow the manifest under data/markdown, reparse local SEC HTML with Docling, preserve page and section metadata, normalize financial tables, create Gemini-compatible narrative and table-row chunks, embed them, and write rows to Supabase Postgres. Gemini's retrieval-document task is used for stored chunk embeddings; its retrieval-query task is used for live questions. The backend must be run with the configured environment in backend/.env. Table normalization is applied by a full ingestion run; existing corpus rows are not changed until that command is rerun.

## Local development

From the repository root, create backend/.env and frontend/.env from their example files and fill in the local credentials. Then use two terminals:

~~~bash
cd backend
uv run uvicorn app.main:app --reload
~~~

~~~bash
cd frontend
pnpm dev
~~~

Open the Vite URL, normally http://localhost:5173. See readmetest.md for database, ingestion, retrieval, authentication, and UI check commands.

## Known differences from the creator reference

- Saved thread listing, message restoration, and SSE progress/answer streaming are implemented.
- The current assistant answers from one initial hybrid retrieval result set; it does not yet use the creator's multi-round PydanticAI search/read tools.
- PostgreSQL full-text ranking uses ts_rank_cd, not BM25.
- A focused SEC/iXBRL table suite and chat-thread checks are in backend/tests; the creator's whole test suite was not copied wholesale.
