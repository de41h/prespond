# Architecture

## Stack

| Part | Choice | Job |
|---|---|---|
| Frontend | Astro + Svelte islands | Pages, call screen, scorecard |
| Backend | FastAPI | Holds the Sarvam key, fetches transcripts, grades |
| Voice agent | Sarvam Samvaad | Plays the seller |
| Grading | Sarvam Prism | Decides the final price and which tactics were used |
| Feedback | Sarvam 105B | Explains the result and suggests what to say next time |
| Database | Neon Postgres, through Tortoise ORM | Stores attempts and grades |
| Cache | Upstash Redis | Limits calls so the credits don't run out |
| Hosting | Vercel | Frontend and backend |

## Flow

1. The user picks a seller. FastAPI creates an attempt and returns the scenario.
2. The browser starts the call with Samvaad's [Web SDK](https://docs.sarvam.ai/voice-agents/deploy/sdks/web). FastAPI gets the signed URL, so the Sarvam key never reaches the browser. Audio goes straight between the browser and Sarvam.
3. When the call ends, the browser sends the interaction ID to FastAPI.
4. FastAPI fetches the transcript from Sarvam. Prism grades it, then 105B writes feedback from the grade. FastAPI saves both.
5. The browser shows the scorecard.

## Scenarios

One Samvaad agent plays every seller. Each scenario is a JSON file passed in as agent variables: the item, the seller's personality, the asking price, the hidden lowest price and the price step (such as ₹10). The seller only names prices in that step. Each file also has a tactics checklist, which stays in the backend for grading.

## Grading

[Prism](https://docs.sarvam.ai/api/token-factory/decisions-api) doesn't write text. It picks from the options we give it, with a probability for each. One request asks everything:

- **Final price** (`choice`): code lists every price step from the lowest price to the asking price, plus "no deal" and "some other price". Prism picks one. If it picks "some other price" or isn't confident, show that the price couldn't be confirmed instead of guessing.
- **Each tactic** (`noul`): a yes/no question, such as "Did the buyer mention a cheaper alternative?"

Code calculates the score from these answers.

## Feedback

105B gets the transcript, the grade and the checklist. It returns JSON: what went well, what was missed and lines to try next time, with quotes from the call. Code drops any quote that isn't in the transcript.

105B never changes the grade. If feedback fails, the scorecard still shows the grade.
