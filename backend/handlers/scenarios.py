import json
import re
from pathlib import Path
from random import choice
from secrets import token_hex

from fastapi import HTTPException
from tortoise.expressions import Q
from tortoise.queryset import QuerySet

from models import Scenario, User

BUILT_IN = Path(__file__).parents[1] / "data"


async def load_data() -> None:
    for file in BUILT_IN.glob("*.json"):
        data = json.loads(file.read_bytes()) | {"private": False}
        await Scenario.update_or_create(data, slug=data["slug"])


def make_slug(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"{words}-{token_hex(4)}".lstrip("-")


def visible_scenarios(user: User) -> QuerySet[Scenario]:
    return Scenario.filter(Q(private=False) | Q(user=user), deleted=False)


async def find_scenario(slug: str, user: User) -> Scenario:
    scenario = await visible_scenarios(user).get_or_none(slug=slug)
    if not scenario: raise HTTPException(404, "Scenario not found")
    return scenario


async def find_own_scenario(slug: str, user: User) -> Scenario:
    scenario = await find_scenario(slug, user)
    if scenario.user_id != user.id: raise HTTPException(403, "You can only change your own scenarios")
    return scenario


async def pick_scenario(slug: str | None, user: User) -> Scenario:
    if slug is not None:
        return await find_scenario(slug, user)
    batch = await user.batch.all().values_list("id", flat=True)
    slugs = await visible_scenarios(user).filter(Q(user=None) | Q(user=user) | Q(id__in=batch)).values_list("slug", flat=True)
    if not slugs:
        raise HTTPException(503, "No practice calls are ready yet")
    return await find_scenario(choice(slugs), user)
