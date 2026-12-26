import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sarvamai import AsyncSarvamAI

from handlers import sarvam, scenarios
from handlers.grading import CHECKLIST, calculate_score
from models import Attempt, Feedback, Grade, Scenario, Transcript
from settings import settings

ALL = "/api/attempts"
TRANSCRIPT = {
    "messages": [
        {"role": "agent", "content": "मदद!"},
        {"role": "user", "content": "Where are you?"},
    ]
}
FEEDBACK = {
    "good": [{"text": "Calm", "quote": "Where are you?"}],
    "bad": [{"text": "Ask for a name", "quote": None}],
    "tips": ["Slow down"],
}


def answers(score=2.9, keys=tuple(CHECKLIST)):
    answer = {"type": "score", "score": score, "confidence": 1}
    return {key: answer | {"legend": {}, "probabilities": {}} for key in keys}


@pytest.fixture
def fake(monkeypatch):
    fake = SimpleNamespace(
        prism=answers(), chat=json.dumps(FEEDBACK), sent=[], broken=None, error=None
    )

    def reply(request):
        part = "prism" if "/systemone" in str(request.url) else "chat"
        fake.sent.append((part, json.loads(request.content)))
        if fake.broken == part:
            if fake.error:
                raise fake.error
            return httpx.Response(400, json={"error": "no"})
        if part == "prism":
            usage = {"input_tokens": 1, "output_tokens": 0}
            body = {"model": "sarvam-prism", "answers": fake.prism, "usage": usage}
        else:
            message = {"role": "assistant", "content": fake.chat}
            choice = {"index": 0, "finish_reason": "stop", "message": message}
            body = {"id": "1", "object": "chat.completion", "created": 1}
            body |= {"model": "sarvam-105b", "choices": [choice]}
        return httpx.Response(200, json=body)

    http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    sdk = AsyncSarvamAI(api_subscription_key="test-key", httpx_client=http)
    monkeypatch.setattr(sarvam, "client", sdk)
    return fake


@pytest.fixture
async def called(attempt, sign_in, user):
    attempt.started_at = datetime.now(UTC)
    attempt.transcript = Transcript.model_validate(TRANSCRIPT)
    await attempt.save()
    sign_in(user)
    return attempt


@pytest.fixture
def grade(client, attempt):
    async def grade():
        return await client.post(f"{ALL}/{attempt.id}/grade")

    return grade


def parts(fake):
    return [part for part, _ in fake.sent]


async def test_new_attempt_gives_the_scene(client, sign_in, user, scenario):
    sign_in(user)
    created = await client.post(ALL)
    assert created.status_code == 201
    attempt = await Attempt.get(user=user)
    assert created.json() == {"id": str(attempt.id), "prompt": "secret"}


async def test_ungraded_attempt_hides_the_scene(client, sign_in, user, attempt):
    sign_in(user)
    assert (await client.get(f"{ALL}/{attempt.id}")).json() == {
        "scenario": {"slug": "s", "title": "T", "prompt": None},
        "transcript": None,
        "grade": None,
        "feedback": None,
    }


async def test_attempt_is_only_for_its_user(client, sign_in, other, called, grade):
    sign_in(other)
    assert (await client.get(f"{ALL}/{called.id}")).status_code == 404
    assert (await grade()).status_code == 404


@pytest.mark.parametrize(
    ("attempt_id", "status"),
    [("00000000-0000-0000-0000-000000000000", 404), ("x", 422)],
)
async def test_unknown_attempt(client, sign_in, user, attempt_id, status):
    sign_in(user)
    assert (await client.get(f"{ALL}/{attempt_id}")).status_code == status
    assert (await client.post(f"{ALL}/{attempt_id}/grade")).status_code == status


async def test_list_shows_only_own_attempts_newest_first(
    client, sign_in, user, other, scenario
):
    old = await Attempt.create(
        user=user, scenario=scenario, grade=Grade(checklist={}, score=0)
    )
    new = await Attempt.create(user=user, scenario=scenario)
    await Attempt.create(user=other, scenario=scenario)
    sign_in(user)
    listed = (await client.get(ALL)).json()
    assert [(a["id"], a["title"], a["score"]) for a in listed] == [
        (str(new.id), "T", None),
        (str(old.id), "T", 0),
    ]
    assert listed[0].keys() == {"id", "title", "created_at", "score"}


async def test_list_can_be_empty(client, sign_in, user):
    sign_in(user)
    assert (await client.get(ALL)).json() == []


@pytest.mark.parametrize(
    ("params", "slug"),
    [({"scenario": "b"}, "b"), ({}, "a")],
    ids=["chosen", "random"],
)
async def test_scenario_can_be_chosen_or_random(
    client, sign_in, user, monkeypatch, params, slug
):
    offered = []
    monkeypatch.setattr(scenarios, "choice", lambda slugs: offered.extend(slugs) or "a")
    for name in ("b", "a"):
        await Scenario.create(
            slug=name, title="T", difficulty="easy", prompt="secret", private=False
        )
    sign_in(user)
    await client.post(ALL, params=params)
    attempt = await Attempt.get().select_related("scenario")
    assert attempt.scenario.slug == slug
    assert sorted(offered) == ([] if params else ["a", "b"])


@pytest.mark.parametrize("slug", ["x", ""])
async def test_unknown_scenario_creates_no_attempt(
    client, sign_in, user, scenario, slug
):
    sign_in(user)
    assert (await client.post(ALL, params={"scenario": slug})).status_code == 404
    assert not await Attempt.exists()


async def test_no_scenarios_yet(client, sign_in, user):
    sign_in(user)
    assert (await client.post(ALL)).status_code == 503


@pytest.mark.parametrize("limit", ["user_minutes", "site_minutes"])
async def test_used_up_minutes_block_new_attempts(
    client, sign_in, user, scenario, monkeypatch, limit
):
    monkeypatch.setattr(settings, limit, 0)
    sign_in(user)
    assert (await client.post(ALL)).status_code == 429
    assert not await Attempt.exists()


async def test_grading_needs_a_call(sign_in, user, grade, fake):
    sign_in(user)
    assert (await grade()).status_code == 409
    assert fake.sent == []


async def test_grading_needs_a_transcript(called, grade, fake):
    called.transcript = None
    await called.save()
    assert (await grade()).status_code == 503
    assert fake.sent == []


async def test_grading_shows_and_saves_everything(client, called, grade, fake):
    graded = (await grade()).json()
    assert graded == {
        "scenario": {"slug": "s", "title": "T", "prompt": "secret"},
        "transcript": TRANSCRIPT,
        "grade": {"checklist": dict.fromkeys(CHECKLIST, 4), "score": 75},
        "feedback": FEEDBACK,
    }
    assert (await client.get(f"{ALL}/{called.id}")).json() == graded
    assert (await client.get(ALL)).json()[0]["score"] == 75
    await called.refresh_from_db()
    assert called.graded_at and not called.grading_at


async def test_grading_twice_pays_once(called, grade, fake):
    first = (await grade()).json()
    assert (await grade()).json() == first
    assert parts(fake) == ["prism", "chat"]


async def test_grading_at_the_same_time_pays_once(called, grade, fake):
    replies = await asyncio.gather(*(grade() for _ in range(3)))
    assert sorted(reply.status_code for reply in replies) == [200, 503, 503]
    assert parts(fake) == ["prism", "chat"]


@pytest.mark.parametrize(
    ("minutes", "status"), [(4, 503), (6, 200)], ids=["running", "crashed"]
)
async def test_only_a_crashed_grading_can_be_taken_over(
    called, grade, fake, minutes, status
):
    called.grading_at = datetime.now(UTC) - timedelta(minutes=minutes)
    await called.save()
    assert (await grade()).status_code == status
    assert bool(fake.sent) == (status == 200)


@pytest.mark.parametrize("error", [None, httpx.ConnectError("no"), httpx.ReadTimeout("no")])
@pytest.mark.parametrize(
    ("broken", "retried"), [("prism", ["prism", "chat"]), ("chat", ["chat"])]
)
async def test_grading_carries_on_where_sarvam_failed(
    client, called, grade, fake, broken, retried, error
):
    fake.broken, fake.error = broken, error
    assert (await grade()).status_code == 502
    seen = (await client.get(f"{ALL}/{called.id}")).json()
    assert seen["feedback"] is None and seen["scenario"]["prompt"] is None
    assert bool(seen["grade"]) == (broken == "chat")
    fake.broken = None
    fake.sent.clear()
    assert (await grade()).status_code == 200
    assert parts(fake) == retried


@pytest.mark.parametrize(
    "chat",
    [
        None,
        "",
        "Good job!",
        "{}",
        json.dumps(FEEDBACK)[:-5],
        json.dumps(FEEDBACK | {"score": 100}),
        json.dumps(FEEDBACK | {"tips": "Slow down"}),
        json.dumps(FEEDBACK | {"bad": [{"text": "No quote"}]}),
    ],
)
async def test_unusable_feedback_can_be_retried(called, grade, fake, chat):
    fake.chat = chat
    assert (await grade()).status_code == 502
    await called.refresh_from_db()
    assert called.grade and not called.feedback and not called.graded_at
    fake.chat = json.dumps(FEEDBACK)
    assert (await grade()).status_code == 200


@pytest.mark.parametrize(
    "prism",
    [{}, answers(keys=("location",)), answers(score=9), answers(score=-2)],
    ids=["empty", "partial", "too high", "too low"],
)
async def test_unusable_grades_can_be_retried(called, grade, fake, prism):
    fake.prism = prism
    assert (await grade()).status_code == 502
    await called.refresh_from_db()
    assert not called.grade
    fake.prism = answers()
    assert (await grade()).status_code == 200


@pytest.mark.parametrize(("score", "total"), [(0, 0), (4, 100)])
async def test_worst_and_best_grades(called, grade, fake, score, total):
    fake.prism = answers(score=score)
    assert (await grade()).json()["grade"]["score"] == total


async def test_prism_gets_the_transcript_and_whole_checklist(called, grade, fake):
    await grade()
    sent = dict(fake.sent)["prism"]
    assert sent["state"] == TRANSCRIPT
    assert sent["questions"].keys() == CHECKLIST.keys()
    for key, question in sent["questions"].items():
        assert CHECKLIST[key] in question["instructions"]
        assert "# First aid" in question["instructions"]
        assert "@" not in question["instructions"]
        assert len(question["criteria"]) == 5
        assert question["criteria"][0].startswith("Not done")


async def test_105b_gets_the_call_and_the_shape_of_the_feedback(called, grade, fake):
    await grade()
    sent = dict(fake.sent)["chat"]
    schema = sent["response_format"]["json_schema"]
    assert schema["strict"] and schema["schema"] == Feedback.model_json_schema()
    content = sent["messages"][1]["content"]
    assert "मदद!" in content
    call = json.loads(content)
    assert call["transcript"] == TRANSCRIPT["messages"]
    assert call["scenario"] == "secret"
    assert call["grades"] == dict.fromkeys(CHECKLIST.values(), 4)
    assert "# First aid" in call["notes"]


@pytest.mark.parametrize(
    ("levels", "score"), [([1], 0), ([3], 50), ([5], 100), ([1, 5, 5], 67)]
)
def test_score_runs_from_0_to_100(levels, score):
    checklist = {str(item): level for item, level in enumerate(levels)}
    assert calculate_score(checklist) == score
