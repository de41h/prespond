# Agent guide

Prespond is a voice app for practising being a 112 operator: you answer a call from a panicking AI caller, in your own language.

- [Goal](docs/goal.md): what we're building
- [Hackathon notes](docs/sarvam.md): rules, scoring and links

## Folders

- `frontend/`: Astro and Svelte
- `backend/`: FastAPI, with Tortoise ORM
- `backend/data/`: emergency scenes as JSON
- `backend/pipe/`: the AI caller, built with Pipecat

## Guidelines

- Keep it simple. This is a five-day hackathon project.
- Keep API keys in the backend, and never commit them.
- Prism grades the call, 105B writes the feedback, and code calculates the score.
- Medical advice and its grading must come from published guidance. Never let a model make it up.
- Use real emergency numbers, but make up scenarios, callers and addresses.
- Check the [Sarvam docs](https://docs.sarvam.ai/llms.txt) instead of guessing how an API works.
- Make tests tight but thorough, covering everything that might go wrong. Nobody reads them, so leave out comments, docs and type annotations.
- Go easy on live calls, since credits are limited.
- Only change docs when they are incorrect or it is necessary.
