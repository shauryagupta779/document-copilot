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

`/health` should return `200`; `/auth/me` and `/chat/turn` should return `401` without a bearer token. After signing in with an approved Supabase Auth account, an authorized `/auth/me` request should return that account's id and email:

```bash
curl -i \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  http://localhost:8000/auth/me
```

Set `SUPABASE_ACCESS_TOKEN` only in your local shell. Do not commit it. The authenticated chat request returns a clearly marked stub message until Gemini and document retrieval are connected:

```bash
curl -i -X POST http://localhost:8000/chat/turn \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"How did Apple describe Services?"}'
```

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
6. Submit a prompt on `/chats`; it should call the protected `/chat/turn` endpoint and show the stub response. This confirms the UI-to-API auth path; it does not test Gemini, retrieval, saved conversation history, or citations.

A live email signup/confirmation test is not part of this setup because public signup and email confirmation are disabled.

## Current check results

- Backend Ruff passed. An in-process ASGI smoke check returned `200` for `/health`, `401` for `/auth/me` without a token, and `401` for `/chat/turn` without a token. With a mocked authenticated user, `/chat/turn` returned `200` and `mode: "stub"`.
- Frontend `pnpm lint` and `pnpm build` passed after the chat shell changes. Vite reports a bundle-size advisory (about 528 kB minified); it does not fail the build.
- The existing backend pytest command reports no tests collected yet.
