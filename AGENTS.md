# Agent guide

Cheapskate is a voice app for practising bargaining with an AI seller.

## Docs

- [Goal](docs/goal.md): what we're building
- [Architecture](docs/archtitecture.md): the stack and how it fits together
- [Hackathon notes](docs/sarvam.md): rules, scoring and Sarvam products

## Folders

- `frontend/`: Astro and Svelte
- `backend/`: FastAPI, with Tortoise ORM
- `backend/data/`: seller scenarios as JSON

## Guidelines

- Keep it simple. This is a five-day hackathon project.
- Keep API keys in the backend, and never commit them.
- Prism grades the call, 105B writes the feedback, and code calculates the score.
- Check the [Sarvam docs](https://docs.sarvam.ai/llms.txt) instead of guessing how an API works.
- Go easy on live calls, since credits are limited.
- Update the docs when the design changes.
