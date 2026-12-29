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
uv run uvicorn app.main:app --reload
```

In another terminal, check health and that a request without a token is rejected:

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/auth/me
```

`/health` should return `200`; `/auth/me` should return `401` without a bearer token. After signing in with an approved Supabase Auth account, an authorized request should return that account's id and email:

```bash
curl -i \
  -H "Authorization: Bearer $SUPABASE_ACCESS_TOKEN" \
  http://localhost:8000/auth/me
```

Set `SUPABASE_ACCESS_TOKEN` only in your local shell. Do not commit it.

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

A live email signup/confirmation test is not part of this setup because public signup and email confirmation are disabled.
