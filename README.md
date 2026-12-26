# Prespond

**Practise taking the emergency call.**

You are the 112 operator. Answer a call from a panicking AI caller in your language, find out where they are and what happened, and send the right help. Then see what you got right and what you forgot to ask.

This is practice only. It never connects to 112 and doesn't replace official operator training. In a real emergency in India, call 112.

Made for the Sarvam Year-End Hackathon with Sarvam (Samvaad, Translate, Prism and 105B), Astro, Svelte, FastAPI, Neon and Vercel. Only the backend skeleton runs so far.

## Run the backend

You need [uv](https://docs.astral.sh/uv/) and a Postgres database.

```bash
cd backend
cp .env.example .env   # then set DATABASE_URL
uv run tortoise migrate
uv run uvicorn main:app --reload
```

Then open http://localhost:8000/api/health.

After changing `models.py`, run `uv run tortoise makemigrations` and `uv run tortoise migrate`.

## Docs

- [Goal](docs/goal.md)
- [Architecture](docs/archtitecture.md)
- [Hackathon notes](docs/sarvam.md)
