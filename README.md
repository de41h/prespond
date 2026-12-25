# Cheapskate

**Practise the negotiation before you pay.**

Bargain by voice with an AI seller, then see the price you got, the lowest they would have accepted, and how to do better next time.

Made for the Sarvam Year-End Hackathon. Early days: only the backend skeleton runs so far.

## Built with

Sarvam (Samvaad, Prism and 105B), Astro, Svelte, FastAPI, Neon, Upstash and Vercel.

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
