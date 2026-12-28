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
    save_scenario,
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
    batch = set(await user.batch.all().values_list("id", flat=True))
    return await apaginate(
        visible_scenarios(user).order_by("title", "id"),
        transformer=lambda scenarios: [
            {
                "slug": scenario.slug,
                "title": scenario.title,
                "difficulty": scenario.difficulty,
                "private": scenario.private,
                "user_id": scenario.user_id,
                "added": scenario.id in batch,
            }
            for scenario in scenarios
        ],
    )


async def create_scenario(data: ScenarioInput, user: CurrentUser):
    scenario = Scenario(**data.model_dump(), slug=make_slug(data.title), user=user)
    await save_scenario(scenario, user)
    return {"slug": scenario.slug}


async def get_scenario(slug: str, user: CurrentUser):
    scenario = await find_scenario(slug, user)
    finished = await Attempt.filter(scenario=scenario, graded_at__isnull=False).only("id", "user_id", "grade")
    players = {attempt.user_id for attempt in finished}
    mine = scenario.user_id == user.id
    return {
        "slug": scenario.slug,
        "title": scenario.title,
        "difficulty": scenario.difficulty,
        "private": scenario.private,
        "user_id": scenario.user_id,
        "players": len(players),
        "average_score": round(mean(a.grade.score for a in finished if a.grade)) if finished else None,
        "prompt": scenario.prompt if mine or user.id in players else None,
    }


async def edit_scenario(slug: str, data: ScenarioInput, user: CurrentUser):
    scenario = await find_own_scenario(slug, user)
    await save_scenario(scenario.update_from_dict(data.model_dump()), user)


async def add_to_batch(slug: str, user: CurrentUser):
    await user.batch.add(await find_scenario(slug, user))


async def remove_from_batch(slug: str, user: CurrentUser):
    await user.batch.remove(await find_scenario(slug, user))


async def delete_scenario(slug: str, user: CurrentUser):
    scenario = await find_own_scenario(slug, user)
    scenario.deleted = True
    await scenario.save()
