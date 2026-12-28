# Prespond

**Practise taking the emergency call.** Try it at [prespond.dxxxh.duckdns.org](https://prespond.dxxxh.duckdns.org).

You are the 112 operator. Answer a call from a panicking AI caller in your language, find out where they are and what happened, and send the right help. Then see what you got right and what you forgot to ask.

This is practice only. It never connects to 112 and doesn't replace official operator training. In a real emergency in India, call 112.

Made for the Sarvam Year-End Hackathon with Sarvam (Saaras, Bulbul, Prism and 105B), Pipecat, Astro, Svelte, FastAPI, Neon and Vercel.

## Run the backend

You need [uv](https://docs.astral.sh/uv/) and a Postgres database.

```bash
cd backend
cp .env.example .env   # then fill it in
uv run tortoise migrate
uv run uvicorn main:app --reload
```

Then open http://localhost:8000/api/health.

## Run the frontend

You need [Node](https://nodejs.org) 22.23.4 or newer, with the backend running.

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:4321. It passes `/api` on to the backend, so add `http://localhost:4321/api/auth/google/callback` as a redirect URI in your Google OAuth client, and set it as `GOOGLE_REDIRECT_URI` in `backend/.env`.

## Change the database

After changing `models/`, run `uv run tortoise makemigrations` and `uv run tortoise migrate`.

## Docs

- [Goal](docs/goal.md)
- [Hackathon notes](docs/sarvam.md)
