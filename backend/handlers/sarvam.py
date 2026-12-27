import logging
from contextlib import contextmanager

import httpx
from fastapi import HTTPException
from sarvamai import AsyncSarvamAI
from sarvamai.core import ApiError

from settings import settings

client = AsyncSarvamAI(api_subscription_key=settings.sarvam_api_key, timeout=60)


@contextmanager
def clear_errors():
    try: yield
    except (ApiError, httpx.HTTPError, ValueError) as error:
        logging.getLogger(__name__).warning("Sarvam request failed: %s %s", type(error).__name__, error)
        raise HTTPException(502, "Sarvam isn't responding, please try again")


async def ask_prism(state: dict, questions: dict) -> dict:
    with clear_errors(): response = await client.decisions.create(model="sarvam-prism", state=state, questions=questions)
    return response.answers


async def ask_105b(system: str, user: str, name: str, schema: dict) -> str:
    with clear_errors():
        response = await client.chat.completions_v2(
            model="sarvam-105b",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=4096,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
        )
    return response.choices[0].message.content or ""
