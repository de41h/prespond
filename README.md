# Prespond

**Practise taking the 112 call before it's real.**

**[Try it live](https://prespond.dxxxh.duckdns.org)** · **[Watch the demo](https://youtu.be/aTPTtzpVNj4)**

[![Prespond: take the 112 call before it's real](frontend/public/og.png)](https://youtu.be/aTPTtzpVNj4)

When someone dials 112, the operator has to work out where they are, what happened and what help to send, while the caller panics. You can't practise that on a real caller.

In Prespond, you are the operator and AI plays the caller. Answer the call, talk out loud in your own language and send the right help. Then see what you got right, what you missed and what to say next time.

> This is practice only. It never connects to 112 and doesn't replace official operator training. In a real emergency in India, call 112.

Made for the [Sarvam Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon), in the **Learn a New Skill** track.

## What it does

- **Live voice calls** with a caller who panics, answers your questions and reacts to what you say.
- **11 languages** for both the app and the caller: Bengali, English, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu.
- **A score out of 100 and feedback** that quotes what you said.
- **12 built-in emergencies**, from a dog bite to a highway crash. You can also write your own and share them in the marketplace.
- **Saved attempts**, so you can go back over every call.
- **Push to talk** for noisy places.

To try it, you need a Google account and a microphone. Practice time is limited each day.

## How it uses Sarvam

Sarvam runs every step, from hearing you to grading you.

| Sarvam product | What it does | Code |
|---|---|---|
| **Saaras v4** | Turns your speech into text during the call | [`caller.py`](backend/pipe/caller.py) |
| **Sarvam 105B** | Plays the caller, then writes your feedback | [`caller.py`](backend/pipe/caller.py), [`grading.py`](backend/handlers/grading.py) |
| **Bulbul v4** | Gives the caller a voice in each language | [`caller.py`](backend/pipe/caller.py), [`languages.py`](backend/pipe/languages.py) |
| **Sarvam Prism** | Grades the call on [eight things](backend/data/checklist.yaml), such as finding the location | [`grading.py`](backend/handlers/grading.py) |

Prism only picks a level for each item. Plain code adds up the score, and unsafe advice caps it at 40. First aid is checked against [notes](backend/data/aid.md) taken from published guidance, so the AI doesn't make up its own.

The rest is Pipecat for the live call, FastAPI and Postgres (Neon) for the backend, and Astro and Svelte for the frontend, all hosted on Vercel.

## Run it yourself

You need:

- [uv](https://docs.astral.sh/uv/) and [Node](https://nodejs.org) 26
- a Postgres database
- a [Sarvam API key](https://indus.sarvam.ai/key-management)
- a [Google OAuth client](https://console.cloud.google.com/apis/credentials) for a web application, with `http://localhost:4321/api/auth/google/callback` as a redirect URI

### 1. Get the code

```bash
git clone https://github.com/de41h/prespond.git
cd prespond
```

### 2. Start a database

Skip this if you already have one. This one matches the `DATABASE_URL` in `.env.example`.

```bash
docker run -d --name prespond-db -p 5432:5432 -e POSTGRES_USER=user -e POSTGRES_PASSWORD=password -e POSTGRES_DB=prespond postgres
```

### 3. Run the backend

```bash
cd backend
cp .env.example .env
```

Fill in the empty values in `.env`:

| Name | Value |
|---|---|
| `SESSION_SECRET` | The output of `openssl rand -hex 32` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | From your Google OAuth client |
| `SARVAM_API_KEY` | From Sarvam |

`USER_MINUTES` and `SITE_MINUTES` limit the practice time in any 24 hours, for each person and for everyone together.

Then set up the database and start the server:

```bash
uv run tortoise migrate
uv run uvicorn main:app --reload
```

It works if http://localhost:8000/api/health shows `{"status":"ok"}`.

### 4. Run the frontend

In a second terminal, from the `prespond` folder:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:4321, sign in and pick a call.

## Work on it

- **Test:** run `uv run pytest` in `backend/` and `npm test` in `frontend/`. The tests don't need a database or any keys.
- **Change the database:** after editing `models/`, run `uv run tortoise makemigrations`, then `uv run tortoise migrate`.
- **Docs:** [Goal](docs/goal.md) and [hackathon notes](docs/sarvam.md)

## License

[MIT](LICENSE)
