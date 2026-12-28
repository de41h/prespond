import json
from datetime import UTC, datetime

import pytest
from tortoise.exceptions import ValidationError

from handlers import scenarios
from handlers.grading import DATA
from models import Attempt, Grade, Scenario, User
from views.scenarios import ScenarioInput

INPUT = {"title": "Kitchen fire", "difficulty": "easy", "prompt": "secret"}
PUBLIC = INPUT | {"private": False}
ALL = "/api/scenarios"
MINE = f"{ALL}/mine"
BATCH = f"{MINE}/batch"
PLAY_MINE = "/api/attempts?scenario=mine"


@pytest.fixture
async def mine(user):
    return await Scenario.create(
        slug="mine", user=user, title="Kitchen fire", difficulty="easy", prompt="secret"
    )


@pytest.fixture
async def shared(mine):
    mine.private = False
    await mine.save()
    return mine


@pytest.fixture
def finish(scenario, scene):
    async def finish(user, score):
        await Attempt.create(
            user=user,
            scenario=scenario,
            scene=scene,
            grade=Grade(checklist={}, score=score),
            graded_at=datetime.now(UTC),
        )

    return finish


@pytest.fixture
def data(monkeypatch, tmp_path):
    monkeypatch.setattr(scenarios, "BUILT_IN", tmp_path)

    async def load(text):
        (tmp_path / "s.json").write_text(text)
        await scenarios.load_data()

    return load


async def test_new_scenario_is_private_and_belongs_to_its_user(client, sign_in, user):
    sign_in(user)
    created = await client.post(ALL, json=INPUT)
    assert created.status_code == 201
    slug = created.json()["slug"]
    assert slug.startswith("kitchen-fire-")
    summary = {
        "slug": slug,
        "title": "Kitchen fire",
        "difficulty": "easy",
        "private": True,
        "user_id": str(user.id),
    }
    assert (await client.get(ALL)).json()["items"] == [summary | {"added": False}]
    details = {"players": 0, "average_score": None, "prompt": "secret"}
    assert (await client.get(f"{ALL}/{slug}")).json() == summary | details


@pytest.mark.parametrize("method", ["POST", "PUT"])
@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"title": "  "},
        {"title": "a" * 101},
        {"title": None},
        {"difficulty": "x"},
        {"difficulty": "EASY"},
        {"prompt": " \n"},
        {"prompt": "a" * 2568},
        {"private": "x"},
        {"slug": "x"},
        {"user_id": None},
        {"deleted": True},
    ],
    ids=str,
)
async def test_bad_input_changes_nothing(client, sign_in, user, mine, method, bad):
    sign_in(user)
    url = ALL if method == "POST" else MINE
    assert (await client.request(method, url, json=INPUT | bad)).status_code == 422
    saved = await Scenario.get()
    assert (saved.title, saved.prompt) == ("Kitchen fire", "secret")


@pytest.mark.parametrize(
    ("body", "status"),
    [(b"", 422), (b"{", 422), (b"[]", 422), (b"null", 422), (b"\xff", 400)],
    ids=["empty", "broken", "list", "null", "not text"],
)
async def test_unreadable_input_is_refused(client, sign_in, user, body, status):
    sign_in(user)
    kind = {"Content-Type": "application/json"}
    assert (await client.post(ALL, content=body, headers=kind)).status_code == status
    assert not await Scenario.exists()


@pytest.mark.parametrize("field", ["title", "prompt"])
async def test_text_that_cannot_be_stored_is_refused(client, sign_in, user, field):
    sign_in(user)
    reply = await client.post(ALL, json=INPUT | {field: "a\0b"})
    assert reply.status_code == 422
    assert [error["loc"] for error in reply.json()["detail"]] == [["body", field]]
    assert not await Scenario.exists()


@pytest.mark.parametrize("field", INPUT)
async def test_missing_input_is_refused(client, sign_in, user, field):
    sign_in(user)
    rest = {key: value for key, value in INPUT.items() if key != field}
    assert (await client.post(ALL, json=rest)).status_code == 422


async def test_longest_input_fits_and_spaces_are_trimmed(client, sign_in, user):
    sign_in(user)
    longest = INPUT | {"title": f" {'a' * 100} ", "prompt": f" {'b' * 2567} "}
    assert (await client.post(ALL, json=longest)).status_code == 201
    saved = await Scenario.get()
    assert (saved.title, saved.prompt) == ("a" * 100, "b" * 2567)
    assert len(saved.slug) <= 255


async def test_shortest_input_fits(client, sign_in, user):
    sign_in(user)
    shortest = INPUT | {"title": "a", "prompt": "b"}
    assert (await client.post(ALL, json=shortest)).status_code == 201


@pytest.mark.parametrize("title", ["Kitchen fire", "रसोई में आग", "🔥", "../a?b#c"])
async def test_same_title_gets_its_own_safe_slug(client, sign_in, user, title):
    sign_in(user)
    for _ in range(2):
        sent = await client.post(ALL, json=INPUT | {"title": title})
        slug = sent.json()["slug"]
        assert slug.replace("-", "").isalnum() and slug.isascii()
        assert (await client.get(f"{ALL}/{slug}")).json()["title"] == title
    assert len((await client.get(ALL)).json()["items"]) == 2


async def test_owner_can_edit_everything(client, sign_in, user, mine):
    sign_in(user)
    edited = {
        "title": "Gas leak",
        "difficulty": "hard",
        "prompt": "new",
        "private": False,
    }
    assert (await client.put(MINE, json=edited)).status_code == 204
    seen = (await client.get(MINE)).json()
    assert {key: seen[key] for key in edited} == edited


async def test_editing_without_private_makes_it_private(client, sign_in, user, shared):
    sign_in(user)
    await client.put(MINE, json=INPUT)
    assert (await client.get(MINE)).json()["private"] is True


async def test_deleted_scenario_is_gone_but_its_attempts_stay(
    client, sign_in, user, mine
):
    sign_in(user)
    attempt = (await client.post(PLAY_MINE)).json()
    assert (await client.delete(MINE)).status_code == 204
    assert (await client.get(MINE)).status_code == 404
    assert (await client.put(MINE, json=INPUT)).status_code == 404
    assert (await client.delete(MINE)).status_code == 404
    assert (await client.get(ALL)).json()["items"] == []
    assert (await client.post(PLAY_MINE)).status_code == 404
    kept = await client.get(f"/api/attempts/{attempt['id']}")
    assert kept.json()["scenario"]["title"] == "Kitchen fire"


@pytest.mark.parametrize("slug", ["mine", "s"], ids=["shared", "built-in"])
async def test_only_the_owner_can_edit_or_delete(
    client, sign_in, user, other, shared, scenario, slug
):
    sign_in(other)
    url = f"{ALL}/{slug}"
    assert (await client.put(url, json=INPUT)).status_code == 403
    assert (await client.delete(url)).status_code == 403
    owner = str(user.id) if slug == "mine" else None
    assert (await client.get(url)).json()["user_id"] == owner


async def test_unknown_scenario(client, sign_in, user):
    sign_in(user)
    assert (await client.get(MINE)).status_code == 404
    assert (await client.put(MINE, json=INPUT)).status_code == 404
    assert (await client.delete(MINE)).status_code == 404


async def test_owner_can_play_a_private_scenario(client, sign_in, user, mine):
    sign_in(user)
    assert (await client.post(PLAY_MINE)).status_code == 201


async def test_random_call_can_be_your_own_private_scenario(client, sign_in, user, mine):
    sign_in(user)
    assert (await client.post("/api/attempts")).status_code == 201


async def test_random_call_is_never_a_strangers(client, sign_in, other, shared):
    sign_in(other)
    assert (await client.post("/api/attempts")).status_code == 503
    assert not await Attempt.exists()


async def added(client):
    return {item["slug"]: item["added"] for item in (await client.get(ALL)).json()["items"]}


async def test_batch_is_kept_per_user(client, sign_in, user, other, scenario, shared):
    sign_in(other)
    assert await added(client) == {"mine": False, "s": False}
    for _ in range(2):
        assert (await client.put(BATCH)).status_code == 204
        assert await added(client) == {"mine": True, "s": False}
    sign_in(user)
    assert await added(client) == {"mine": False, "s": False}
    assert (await client.delete(BATCH)).status_code == 204
    sign_in(other)
    assert await added(client) == {"mine": True, "s": False}
    for _ in range(2):
        assert (await client.delete(BATCH)).status_code == 204
        assert await added(client) == {"mine": False, "s": False}


async def test_random_call_can_come_from_your_batch(client, sign_in, other, shared):
    sign_in(other)
    await client.put(BATCH)
    assert (await client.post("/api/attempts")).status_code == 201


@pytest.mark.parametrize("change", [{"private": True}, {"deleted": True}], ids=str)
async def test_batch_drops_scenarios_that_are_taken_back(client, sign_in, other, shared, change):
    sign_in(other)
    await client.put(BATCH)
    await shared.update_from_dict(change).save()
    assert await added(client) == {}
    assert (await client.post("/api/attempts")).status_code == 503
    assert (await client.put(BATCH)).status_code == 404


async def test_batch_needs_a_scenario_you_can_see(client, sign_in, other, mine):
    sign_in(other)
    for url in (BATCH, f"{ALL}/x/batch"):
        assert (await client.put(url)).status_code == 404
        assert (await client.delete(url)).status_code == 404
    assert not await other.batch.all()


async def test_private_scenario_does_not_exist_for_others(client, sign_in, other, mine):
    sign_in(other)
    assert (await client.get(ALL)).json()["items"] == []
    assert (await client.get(MINE)).status_code == 404
    assert (await client.put(MINE, json=INPUT)).status_code == 404
    assert (await client.delete(MINE)).status_code == 404
    assert (await client.post(PLAY_MINE)).status_code == 404
    assert (await client.post("/api/attempts")).status_code == 503


async def test_others_can_play_a_shared_scenario(
    client, sign_in, user, other, shared
):
    sign_in(other)
    listed = (await client.get(ALL)).json()["items"]
    assert [item["user_id"] for item in listed] == [str(user.id)]
    assert (await client.get(MINE)).json()["prompt"] is None
    assert (await client.post(PLAY_MINE)).status_code == 201


async def test_attempts_survive_a_scenario_turning_private(
    client, sign_in, other, shared
):
    sign_in(other)
    attempt = (await client.post(PLAY_MINE)).json()
    shared.private = True
    await shared.save()
    assert (await client.post(PLAY_MINE)).status_code == 404
    assert (await client.get(f"/api/attempts/{attempt['id']}")).status_code == 200


@pytest.fixture
async def full(shared, monkeypatch):
    monkeypatch.setattr(scenarios, "MAX_SHARED", 1)


async def test_only_so_many_scenarios_can_be_shared(client, sign_in, user, full):
    sign_in(user)
    refused = await client.post(ALL, json=PUBLIC)
    assert refused.status_code == 409 and "up to 1 scenarios" in refused.json()["detail"]
    assert await Scenario.all().count() == 1
    made = await client.post(ALL, json=INPUT)
    assert made.status_code == 201
    url = f"{ALL}/{made.json()['slug']}"
    assert (await client.put(url, json=PUBLIC | {"title": "New"})).status_code == 409
    seen = (await client.get(url)).json()
    assert (seen["title"], seen["private"]) == ("Kitchen fire", True)


async def test_shared_scenario_can_be_edited_at_the_limit(client, sign_in, user, full):
    sign_in(user)
    assert (await client.put(MINE, json=PUBLIC | {"title": "New"})).status_code == 204
    assert (await client.get(MINE)).json()["title"] == "New"


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
async def test_taking_a_scenario_back_makes_room(client, sign_in, user, full, method):
    sign_in(user)
    body = {"json": INPUT} if method == "PUT" else {}
    assert (await client.request(method, MINE, **body)).status_code == 204
    assert (await client.post(ALL, json=PUBLIC)).status_code == 201


async def test_scenarios_of_others_do_not_use_up_the_limit(client, sign_in, other, scenario, full):
    sign_in(other)
    assert (await client.post(ALL, json=PUBLIC)).status_code == 201


def test_fifty_scenarios_can_be_shared():
    assert scenarios.MAX_SHARED == 50


async def test_list_is_sorted_by_title(client, sign_in, user, scenario, mine):
    sign_in(user)
    assert [item["slug"] for item in (await client.get(ALL)).json()["items"]] == ["mine", "s"]


async def test_list_is_split_into_pages(client, sign_in, user, other, mine):
    await Scenario(**INPUT, slug="hidden", user=other).save()
    for slug in ("b", "a"):
        await Scenario(**INPUT, slug=slug, user=user).save()
    sign_in(user)
    seen = []
    for page, count in [(1, 2), (2, 1), (3, 0)]:
        reply = (await client.get(f"{ALL}?page={page}&size=2")).json()
        assert (reply["total"], reply["pages"], reply["page"]) == (3, 2, page)
        assert len(reply["items"]) == count
        seen += [item["slug"] for item in reply["items"]]
    assert seen == ["mine", "b", "a"]


async def test_unfinished_attempts_do_not_count(client, sign_in, user, attempt):
    sign_in(user)
    seen = (await client.get(f"{ALL}/s")).json()
    assert (seen["players"], seen["average_score"]) == (0, None)
    assert seen["prompt"] is None


async def test_finishing_shows_the_prompt_only_to_that_player(
    client, sign_in, user, other, scenario, finish
):
    await finish(user, 40)
    await finish(user, 81)
    sign_in(user)
    seen = (await client.get(f"{ALL}/s")).json()
    assert (seen["players"], seen["average_score"]) == (1, 60)
    assert seen["prompt"] == "secret"
    sign_in(other)
    assert (await client.get(f"{ALL}/s")).json()["prompt"] is None


async def test_scores_from_other_scenarios_do_not_count(
    client, sign_in, user, other, shared, finish
):
    await finish(other, 40)
    sign_in(other)
    seen = (await client.get(MINE)).json()
    assert (seen["players"], seen["average_score"]) == (0, None)
    assert seen["prompt"] is None


async def test_everyones_scores_are_averaged(client, sign_in, user, other, finish):
    await finish(user, 0)
    await finish(other, 100)
    sign_in(user)
    seen = (await client.get(f"{ALL}/s")).json()
    assert (seen["players"], seen["average_score"]) == (2, 50)


async def test_built_in_scenarios_are_public_and_updated(db, data):
    for prompt in ("old", "new"):
        await data(json.dumps(INPUT | {"slug": "s", "prompt": prompt, "private": True}))
    saved = await Scenario.get(user_id=None)
    assert saved.prompt == "new" and not saved.private


@pytest.mark.parametrize(
    "text",
    ["{", json.dumps(INPUT), json.dumps(INPUT | {"slug": "s", "difficulty": "x"})],
    ids=["broken", "no slug", "bad difficulty"],
)
async def test_bad_built_in_scenario_is_refused(db, data, text):
    with pytest.raises((ValueError, ValidationError)):
        await data(text)
    assert not await Scenario.exists()


@pytest.mark.parametrize("private", [True, False])
async def test_loading_leaves_other_scenarios_alone(mine, data, private):
    mine.private = private
    await mine.save()
    await data(json.dumps(INPUT | {"slug": "s"}))
    await mine.refresh_from_db()
    assert mine.private == private and not mine.deleted and await User.exists()


async def test_removed_built_in_scenario_is_hidden_until_it_returns(client, sign_in, user, attempt, data):
    sign_in(user)
    await data(json.dumps(INPUT | {"slug": "new"}))
    assert [item["slug"] for item in (await client.get(ALL)).json()["items"]] == ["new"]
    assert (await client.post("/api/attempts?scenario=s")).status_code == 404
    assert (await client.get(f"/api/attempts/{attempt.id}")).status_code == 200
    old = attempt.scenario_id
    await data(json.dumps(INPUT | {"slug": "s"}))
    assert [item["slug"] for item in (await client.get(ALL)).json()["items"]] == ["s"]
    assert (await Scenario.get(slug="s")).id == old


async def test_failed_loading_hides_nothing(db, scenario, data):
    with pytest.raises((ValueError, ValidationError)):
        await data(json.dumps({"slug": "new"}))
    await scenario.refresh_from_db()
    assert not scenario.deleted


async def test_the_real_built_in_scenarios_load(db):
    await scenarios.load_data()
    assert scenarios.BUILT_IN == DATA
    files = list(DATA.glob("*.json"))
    assert await Scenario.all().count() == len(files) > 0
    for file in files:
        data = json.loads(file.read_bytes())
        assert data.pop("slug") == file.stem
        ScenarioInput.model_validate(data)
