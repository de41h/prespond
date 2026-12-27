from statistics import mean
from typing import Annotated

from fastapi_pagination import Page
from fastapi_pagination.ext.tortoise import apaginate
from pydantic import StringConstraints

from handlers.auth import CurrentUser
from handlers.scenarios import (
    find_own_scenario,
    find_scenario,
    make_slug,
    visible_scenarios,
)
from models import Attempt, Difficulty, Scenario
from models.base import StrictBaseModel

NO_NULLS = r"^[^\x00]*$"


class ScenarioInput(StrictBaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=NO_NULLS)]
    difficulty: Difficulty
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2567, pattern=NO_NULLS)]
    private: bool = True


async def list_scenarios(user: CurrentUser) -> Page[dict]:
    return await apaginate(
        visible_scenarios(user).order_by("title", "id"),
        transformer=lambda scenarios: [
            {
                "slug": scenario.slug,
                "title": scenario.title,
                "difficulty": scenario.difficulty,
                "private": scenario.private,
                "user_id": scenario.user_id,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
            }
            for scenario in scenarios
        ],
    )


async def create_scenario(data: ScenarioInput, user: CurrentUser):
    scenario = await Scenario.create(**data.model_dump(), slug=make_slug(data.title), user=user)
    return {"slug": scenario.slug}


async def get_scenario(slug: str, user: CurrentUser):
    scenario = await find_scenario(slug, user)
    finished = await Attempt.filter(scenario=scenario, graded_at__isnull=False).only("id", "user_id", "grade")
    players = {attempt.user_id for attempt in finished}  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    mine = scenario.user_id == user.id  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    return {
        "slug": scenario.slug,
        "title": scenario.title,
        "difficulty": scenario.difficulty,
        "private": scenario.private,
        "user_id": scenario.user_id,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        "players": len(players),
        "average_score": round(mean(a.grade.score for a in finished)) if finished else None,
        "prompt": scenario.prompt if mine or user.id in players else None,
    }


async def edit_scenario(slug: str, data: ScenarioInput, user: CurrentUser):
    scenario = await find_own_scenario(slug, user)
    await scenario.update_from_dict(data.model_dump()).save()


async def delete_scenario(slug: str, user: CurrentUser):
    scenario = await find_own_scenario(slug, user)
    scenario.deleted = True
    await scenario.save()
