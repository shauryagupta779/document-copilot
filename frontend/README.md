# Document Copilot frontend

The frontend is a React + TypeScript Vite app. It uses Supabase Auth for analyst sign-in and the FastAPI backend for grounded chat, saved conversations, and source passage context.

## Local setup

Create the local environment file and fill in the Supabase browser values:

~~~bash
cp .env.example .env
pnpm install --frozen-lockfile
~~~

VITE_API_BASE_URL should point to the local FastAPI server, normally http://localhost:8000. VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY come from the Supabase project API settings. The anon key is intended for browser use; never put the service-role key here.

## Run

Start the backend in a separate terminal, then start Vite:

~~~bash
pnpm dev
~~~

Open the URL printed by Vite, normally http://localhost:5173. Sign in with an approved Supabase Auth account. Public sign-up is disabled for this project.

## Checks

~~~bash
pnpm lint
pnpm build
~~~

The chat workspace shows saved conversations from the signed-in user's account. Clicking an inline citation opens its saved excerpt, the full source chunk, nearby chunks, filing metadata, and the SEC filing link.
