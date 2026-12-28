import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from sarvamai import AsyncSarvamAI
from sarvamai.core import http_client

from handlers import grading, sarvam, scenarios
from handlers.calls import LOST_CALL
from handlers.grading import (
    CHECKLIST,
    LEVELS,
    NEEDS_NOTES,
    SAFETY_LEVELS,
    UNSAFE_CAP,
    WEIGHTS,
    calculate_score,
    read,
)
from models import Attempt, Feedback, FeedbackPoint, Grade, Scenario, Transcript
from pipe.languages import LANGUAGES
from settings import settings
from views import attempts

ALL = "/api/attempts"
MARGIN = timedelta(seconds=5)
TRANSCRIPT = {
    "messages": [
        {"role": "agent", "content": "मदद!"},
        {"role": "user", "content": "Where are you?"},
    ]
}
FEEDBACK = {
    "good": [{"text": "Calm", "quote": "Where are you?"}],
    "bad": [],
    "tips": ["Slow down"],
}
POINT = {"text": "Ask for a name", "quote": None}
NO_NAME = ["contact"]


def answer(*chances):
    chances = {str(level): chance for level, chance in enumerate(chances)}
    score = sum(int(level) * chance for level, chance in chances.items())
    rest = {"confidence": 0.5, "legend": dict.fromkeys(chances, "x")}
    return {"type": "score", "score": score, "probabilities": chances} | rest


def answers(level=5, keys=CHECKLIST):
    chances = [0.8 if n == level else 0.05 for n in range(1, 6)]
    return {key: answer(*chances) for key in keys}


@pytest.fixture
def fake(monkeypatch):
    fake = SimpleNamespace(
        prism=answers(), chat=json.dumps(FEEDBACK | {"bad": [POINT]}), sent=[], blips=[], broken=None, error=None
    )

    def reply(request):
        part = "prism" if "/systemone" in str(request.url) else "chat"
        fake.sent.append((part, json.loads(request.content)))
        if part in fake.blips:
            fake.blips.remove(part)
            return httpx.Response(500, json={"error": "no"})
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
    attempt.started_at = attempt.ended_at = datetime.now(UTC)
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


async def test_new_attempt_gives_only_its_id(client, sign_in, user, scenario):
    sign_in(user)
    created = await client.post(ALL)
    assert created.status_code == 201
    attempt = await Attempt.get(user=user)
    assert created.json() == {"id": str(attempt.id)}


async def test_new_attempt_keeps_its_own_scene(client, sign_in, user, scenario, scene):
    sign_in(user)
    await client.post(ALL)
    assert (await Attempt.get()).scene == scene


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


async def test_each_attempt_shows_its_own_details(client, sign_in, user, called, scene):
    scenario = await Scenario.create(
        slug="z", title="Z", difficulty="easy", prompt="p"
    )
    another = await Attempt.create(user=user, scenario=scenario, scene=scene)
    for attempt, slug in [(called, "s"), (another, "z")]:
        seen = (await client.get(f"{ALL}/{attempt.id}")).json()
        assert seen["scenario"]["slug"] == slug


async def test_list_shows_only_own_attempts_newest_first(
    client, sign_in, user, other, scenario, scene
):
    made = {"scenario": scenario, "scene": scene, "started_at": datetime.now(UTC)}
    old = await Attempt.create(user=user, grade=Grade(checklist={}, score=0), **made)
    new = await Attempt.create(user=user, **made)
    await Attempt.create(user=other, **made)
    sign_in(user)
    listed = (await client.get(ALL)).json()["items"]
    assert [(a["id"], a["title"], a["score"]) for a in listed] == [
        (str(new.id), "T", None),
        (str(old.id), "T", 0),
    ]
    assert listed[0].keys() == {"id", "title", "created_at", "score"}


async def test_unanswered_calls_are_not_listed(client, sign_in, user, attempt):
    sign_in(user)
    assert (await client.get(ALL)).json()["items"] == []


async def test_list_is_split_into_pages(client, sign_in, user, other, scenario, scene):
    made = [await Attempt.create(user=user, scenario=scenario, scene=scene) for _ in range(3)]
    await Attempt.create(user=other, scenario=scenario, scene=scene)
    await Attempt.all().update(created_at=datetime.now(UTC), started_at=datetime.now(UTC))
    sign_in(user)
    seen = []
    for page, count in [(1, 2), (2, 1), (3, 0)]:
        reply = (await client.get(f"{ALL}?page={page}&size=2")).json()
        assert (reply["total"], reply["pages"], reply["page"]) == (3, 2, page)
        assert len(reply["items"]) == count
        seen += [item["id"] for item in reply["items"]]
    assert seen == [str(attempt.id) for attempt in reversed(made)]


@pytest.mark.parametrize("url", [ALL, "/api/scenarios"])
@pytest.mark.parametrize("query", ["page=0", "page=x", "size=0", "size=101"])
async def test_bad_page_is_refused(client, sign_in, user, url, query):
    sign_in(user)
    assert (await client.get(f"{url}?{query}")).status_code == 422


async def test_list_can_be_empty(client, sign_in, user):
    sign_in(user)
    assert (await client.get(ALL)).json()["items"] == []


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


@pytest.mark.parametrize(
    ("ago", "status"), [(LOST_CALL - MARGIN, 503), (LOST_CALL + MARGIN, 410)], ids=["running", "lost"]
)
async def test_grading_needs_a_transcript(called, grade, fake, ago, status):
    called.transcript = called.ended_at = None
    called.started_at = datetime.now(UTC) - ago
    await called.save()
    assert (await grade()).status_code == status
    assert fake.sent == []


async def test_old_call_with_a_transcript_can_be_graded(called, grade, fake):
    called.started_at = datetime.now(UTC) - 2 * LOST_CALL
    await called.save()
    assert (await grade()).status_code == 200


@pytest.mark.parametrize("ended", [True, False], ids=["last save lands", "last save lost"])
async def test_call_without_an_end_is_graded_after_a_moment(called, grade, fake, monkeypatch, ended):
    async def sleep(seconds):
        waits.append(seconds)
        if ended:
            await Attempt.all().update(transcript=full, ended_at=datetime.now(UTC))

    waits = []
    full = Transcript.model_validate({"messages": TRANSCRIPT["messages"] * 2})
    called.ended_at = None
    await called.save()
    monkeypatch.setattr(attempts, "asyncio", SimpleNamespace(sleep=sleep))
    graded = await grade()
    assert graded.status_code == 200 and waits == [attempts.LAST_WORDS]
    expected = full.model_dump() if ended else TRANSCRIPT
    assert graded.json()["transcript"] == expected
    assert dict(fake.sent)["prism"]["state"]["transcript"] == expected["messages"]
    await grade()
    assert len(waits) == 1


async def test_used_up_minutes_do_not_stop_grading(called, grade, fake, monkeypatch):
    monkeypatch.setattr(settings, "user_minutes", 0)
    assert (await grade()).status_code == 200


async def test_grading_shows_everything(called, grade, fake):
    assert (await grade()).json() == {
        "scenario": {"slug": "s", "title": "T", "prompt": "secret"},
        "transcript": TRANSCRIPT,
        "grade": {"checklist": dict.fromkeys(CHECKLIST, 5), "score": 100},
        "feedback": FEEDBACK,
    }


async def test_grading_is_saved(client, called, grade, fake):
    graded = (await grade()).json()
    assert (await client.get(f"{ALL}/{called.id}")).json() == graded


async def test_score_is_listed(client, called, grade, fake):
    await grade()
    assert (await client.get(ALL)).json()["items"][0]["score"] == 100


async def test_grading_finishes_its_claim(called, grade, fake):
    await grade()
    await called.refresh_from_db()
    assert called.graded_at and not called.grading_at


@pytest.fixture
async def edited(called, scenario):
    await scenario.update_from_dict({"title": "New", "prompt": "new secret", "private": True}).save()


async def test_editing_a_scenario_does_not_change_what_is_graded(edited, grade, fake):
    await grade()
    assert dict(fake.sent)["prism"]["state"]["scene"] == "secret"
    assert json.loads(dict(fake.sent)["chat"]["messages"][1]["content"])["scenario"] == "secret"


async def test_editing_a_scenario_is_not_shown_in_old_attempts(edited, grade, fake):
    assert (await grade()).json()["scenario"] == {"slug": "s", "title": "T", "prompt": "secret"}


async def test_editing_a_scenario_does_not_rename_old_attempts(client, edited):
    assert (await client.get(ALL)).json()["items"][0]["title"] == "T"


@pytest.mark.parametrize("step", ["grade_call", "write_feedback"])
async def test_grading_keeps_the_end_of_the_call(called, grade, fake, monkeypatch, step):
    full = Transcript.model_validate({"messages": TRANSCRIPT["messages"] * 2})
    ended = datetime.now(UTC)
    real = getattr(attempts, step)

    async def slow(*given):
        await Attempt.all().update(transcript=full, ended_at=ended)
        return await real(*given)

    called.ended_at = None
    await called.save()
    monkeypatch.setattr(attempts, "LAST_WORDS", 0)
    monkeypatch.setattr(attempts, step, slow)
    assert (await grade()).status_code == 200
    await called.refresh_from_db()
    assert (called.transcript, called.ended_at) == (full, ended)
    assert called.grade and called.feedback and called.graded_at


async def test_grading_twice_pays_once(called, grade, fake):
    first = (await grade()).json()
    assert (await grade()).json() == first
    assert parts(fake) == ["prism", "chat"]


async def test_grading_at_the_same_time_pays_once(called, grade, fake):
    replies = await asyncio.gather(*(grade() for _ in range(3)))
    assert sorted(reply.status_code for reply in replies) == [200, 503, 503]
    assert parts(fake) == ["prism", "chat"]


async def test_grading_one_attempt_leaves_the_others_alone(called, grade, fake):
    now = datetime.now(UTC)
    owner = {"user_id": called.user_id, "scenario_id": called.scenario_id, "scene": called.scene}
    busy = await Attempt.create(**owner, grading_at=now)
    assert (await grade()).status_code == 200
    await busy.refresh_from_db()
    assert busy.grading_at == now and not busy.graded_at


async def test_graded_attempt_cannot_be_claimed_again(called, grade, fake):
    await grade()
    with pytest.raises(HTTPException, check=lambda e: e.status_code == 503):
        async with grading.claim_grading(called.id):
            pass


async def test_grade_saved_just_before_the_claim_is_not_paid_for_again(
    called, grade, fake, monkeypatch
):
    @asynccontextmanager
    async def claim_grading(attempt_id):
        saved = Grade(checklist=dict.fromkeys(CHECKLIST, 5), score=100)
        await Attempt.filter(id=attempt_id).update(grade=saved)
        yield

    monkeypatch.setattr(attempts, "claim_grading", claim_grading)
    assert (await grade()).json()["feedback"] == FEEDBACK
    assert parts(fake) == ["chat"]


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
    client, called, grade, fake, broken, retried, error, caplog
):
    fake.broken, fake.error = broken, error
    assert (await grade()).status_code == 502
    assert "Sarvam request failed" in caplog.text
    assert settings.sarvam_api_key not in caplog.text
    seen = (await client.get(f"{ALL}/{called.id}")).json()
    assert seen["feedback"] is None and seen["scenario"]["prompt"] is None
    assert bool(seen["grade"]) == (broken == "chat")
    fake.broken = None
    fake.sent.clear()
    assert (await grade()).status_code == 200
    assert parts(fake) == retried


@pytest.mark.parametrize("broken", ["prism", "chat"])
async def test_a_blip_does_not_stop_grading(called, grade, fake, broken, monkeypatch):
    monkeypatch.setattr(http_client, "_retry_timeout", lambda **_: 0)
    fake.blips = [broken]
    assert (await grade()).status_code == 200
    assert parts(fake).count(broken) == 2


@pytest.mark.parametrize(
    "chat",
    [
        None,
        json.dumps({"good": [], "bad": [], "tips": []}),
        json.dumps(FEEDBACK | {"good": []}),
        json.dumps(FEEDBACK | {"tips": []}),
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
    [
        {},
        answers(keys=list(CHECKLIST)[1:]),
        answers() | {"location": answer()},
        answers() | {"location": answer(0, 0, 0, 0, 0, 1)},
    ],
    ids=["empty", "partial", "no levels", "too many levels"],
)
async def test_unusable_grades_can_be_retried(called, grade, fake, prism):
    fake.prism = prism
    assert (await grade()).status_code == 502
    await called.refresh_from_db()
    assert not called.grade
    fake.prism = answers()
    assert (await grade()).status_code == 200


@pytest.mark.parametrize(
    ("level", "total"), [(1, 0), (2, 25), (3, 50), (4, 75), (5, 100)]
)
async def test_levels_become_the_score(called, grade, fake, level, total):
    fake.prism = answers(level) | answers(5, ["safety"])
    graded = (await grade()).json()["grade"]
    levels = dict.fromkeys(CHECKLIST, level) | {"safety": 5}
    assert graded == {"checklist": levels, "score": total}


@pytest.mark.parametrize("item", CHECKLIST)
async def test_each_item_gets_its_own_level(called, grade, fake, item):
    fake.prism = answers() | answers(2, [item])
    checklist = (await grade()).json()["grade"]["checklist"]
    assert checklist == dict.fromkeys(CHECKLIST, 5) | {item: 2}


async def test_unsure_answers_take_the_likeliest_level(called, grade, fake):
    fake.prism = dict.fromkeys(CHECKLIST, answer(0.3, 0.1, 0.1, 0.1, 0.4))
    checklist = (await grade()).json()["grade"]["checklist"]
    assert checklist == dict.fromkeys(CHECKLIST, 5)


@pytest.mark.parametrize(
    ("level", "score"), [(1, UNSAFE_CAP), (2, UNSAFE_CAP), (3, 100), (4, 100)]
)
async def test_unsafe_advice_caps_the_score(called, grade, fake, level, score):
    fake.prism = answers() | answers(level, ["safety"])
    graded = (await grade()).json()["grade"]
    assert graded["checklist"]["safety"] == level and graded["score"] == score


def test_checklist_is_ready_to_use():
    assert all(isinstance(item, str) for item in CHECKLIST.values())
    assert NEEDS_NOTES < CHECKLIST.keys()
    assert WEIGHTS["safety"] == 0
    assert all(weight > 0 for item, weight in WEIGHTS.items() if item != "safety")
    assert len(LEVELS) == len(SAFETY_LEVELS) == 5
    assert read("grade").count("@item") == 1


@pytest.fixture
async def prism(called, grade, fake):
    await grade()
    return dict(fake.sent)["prism"]


@pytest.fixture
async def chat(called, grade, fake):
    await grade()
    return dict(fake.sent)["chat"]


async def test_prism_gets_only_the_scene_and_the_call(prism):
    assert prism["model"] == "sarvam-prism"
    assert prism["state"] == {"scene": "secret", "transcript": TRANSCRIPT["messages"]}


async def test_prism_is_asked_about_every_item(prism):
    assert list(prism["questions"]) == list(CHECKLIST)


@pytest.mark.parametrize("item", CHECKLIST)
async def test_prism_question(prism, item):
    text = read("grade").replace("@item", CHECKLIST[item])
    if item in ("instructions", "safety"):
        text += f"\n# Notes\n{read('aid')}"
    levels = SAFETY_LEVELS if item == "safety" else LEVELS
    assert prism["questions"][item] == {"type": "score", "instructions": text, "criteria": levels}


async def test_105b_settings(chat):
    assert (chat["model"], chat["max_tokens"]) == ("sarvam-105b", 4096)


@pytest.mark.parametrize("code", LANGUAGES)
async def test_105b_gets_our_rules_in_the_language_of_the_call(called, grade, fake, code):
    called.language = code
    await called.save()
    await grade()
    messages = dict(fake.sent)["chat"]["messages"]
    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[0]["content"] == read("feedback").replace("@language", LANGUAGES[code][0])
    assert "@language" not in messages[0]["content"]


async def test_105b_gets_the_whole_call(chat):
    assert json.loads(chat["messages"][1]["content"]) == {
        "transcript": "agent: मदद!\nuser: Where are you?",
        "scenario": "secret",
        "did_well": [item for key, item in CHECKLIST.items() if key != "safety"],
        "missed": [],
        "notes": f"{read('aid')}\n{read('protocol')}",
    }


async def test_105b_gets_indian_scripts_unescaped(chat):
    assert "मदद!" in chat["messages"][1]["content"]


async def test_105b_hears_what_was_missed_with_the_worst_first(called, grade, fake):
    low = ["contact", "people", "location", "safety"]
    fake.prism = answers(4) | answers(3, low) | answers(2, ["safety"])
    await grade()
    call = json.loads(dict(fake.sent)["chat"]["messages"][1]["content"])
    assert call["missed"] == [CHECKLIST[key] for key in ("safety", "location", "people", "contact")]
    assert call["did_well"] == [item for key, item in CHECKLIST.items() if key not in low]


@pytest.mark.parametrize(("level", "missed"), [(1, True), (2, True), (3, False), (4, False), (5, False)])
async def test_only_unsafe_advice_is_criticised(called, grade, fake, level, missed):
    fake.prism = answers() | answers(level, ["safety"])
    fake.chat = json.dumps(FEEDBACK | {"bad": [POINT]})
    assert (await grade()).json()["feedback"]["bad"] == [POINT] * missed
    call = json.loads(dict(fake.sent)["chat"]["messages"][1]["content"])
    assert call["missed"] == [CHECKLIST["safety"]] * missed
    assert CHECKLIST["safety"] not in call["did_well"]


@pytest.mark.parametrize(
    ("level", "good", "bad"), [(5, (1, 3), (0, 0)), (1, (0, 0), (1, 3))], ids=["perfect", "hopeless"]
)
async def test_105b_must_fill_only_the_lists_that_fit(called, grade, fake, level, good, bad):
    fake.prism = answers(level)
    fake.chat = json.dumps({"good": [POINT] * 5, "bad": [POINT] * 5, "tips": ["T"] * 5})
    feedback = (await grade()).json()["feedback"]
    assert [len(feedback[name]) for name in ("good", "bad", "tips")] == [good[1], bad[1], 3]
    shape = dict(fake.sent)["chat"]["response_format"]
    assert shape["type"] == "json_schema" and shape["json_schema"]["strict"]
    schema = Feedback.model_json_schema()
    for name, (least, most) in {"good": good, "bad": bad, "tips": (1, 3)}.items():
        schema["properties"][name] |= {"minItems": least, "maxItems": most}
    assert shape["json_schema"]["schema"] == schema


async def test_missing_criticism_can_be_retried(called, grade, fake):
    fake.prism = answers() | answers(1, NO_NAME)
    fake.chat = json.dumps(FEEDBACK)
    assert (await grade()).status_code == 502
    fake.chat = json.dumps(FEEDBACK | {"bad": [POINT]})
    assert (await grade()).json()["feedback"]["bad"] == [POINT]


async def test_feedback_saved_before_with_blank_lists_still_opens(client, called):
    called.feedback = Feedback(good=[], bad=[], tips=[])
    await called.save()
    assert (await client.get(f"{ALL}/{called.id}")).json()["feedback"] == {"good": [], "bad": [], "tips": []}


@pytest.mark.parametrize(
    ("chances", "level"),
    [
        ((0.24, 0.34, 0.06, 0.07, 0.3), 2),
        ((0.3, 0.2, 0.05, 0.05, 0.4), 1),
        ((0.3, 0.1, 0.1, 0.1, 0.4), 5),
        ((0.04, 0.04, 0.02, 0.03, 0.87), 5),
        ((0.1, 0.1, 0.5, 0.1, 0.2), 3),
    ],
)
async def test_split_votes_for_unsafe_advice_are_counted_together(called, grade, fake, chances, level):
    fake.prism = answers() | {"safety": answer(*chances)}
    graded = (await grade()).json()["grade"]
    assert graded["checklist"]["safety"] == level
    assert graded["score"] == (UNSAFE_CAP if level < 3 else 100)


def test_feedback_prompt_names_the_safety_item():
    assert f'"{CHECKLIST["safety"].rstrip(".")}"' in read("feedback")


def test_feedback_finds_the_quote_before_writing_about_it():
    assert list(FeedbackPoint.model_fields) == ["quote", "text"]


@pytest.mark.parametrize("name", ["aid", "call", "feedback", "grade", "protocol"])
def test_prompts_waste_no_tokens_on_hidden_notes(name):
    assert "<!--" not in read(name)


@pytest.mark.parametrize(
    ("quote", "shown"),
    [
        ("Where are you?", "Where are you?"),
        ("Where", "Where"),
        ("user: Where are you?", "Where are you?"),
        ("Calm down!", None),
        ("मदद!", None),
        ("", None),
        ("user:", None),
        (None, None),
    ],
    ids=["whole", "part", "labelled", "made up", "caller's words", "empty", "only a label", "none"],
)
async def test_only_the_operators_own_words_are_quoted(
    called, grade, fake, quote, shown
):
    point = {"quote": quote, "text": "T"}
    fake.prism = answers() | answers(1, NO_NAME)
    fake.chat = json.dumps({"good": [point], "bad": [point], "tips": ["T"]})
    feedback = (await grade()).json()["feedback"]
    assert [p["quote"] for p in feedback["good"] + feedback["bad"]] == [shown] * 2


@pytest.mark.parametrize(
    ("levels", "score"),
    [
        ({}, 100),
        (dict.fromkeys(CHECKLIST, 1) | {"safety": 5}, 0),
        (dict.fromkeys(CHECKLIST, 3), 50),
        (dict.fromkeys(CHECKLIST, 1), 0),
        ({"location": 1}, 75),
        ({"location": 3}, 88),
        ({"contact": 1}, 95),
        ({"location": 1, "people": 1}, 55),
        ({"manner": 1}, 100),
        ({"safety": 1}, UNSAFE_CAP),
        ({"safety": 2}, UNSAFE_CAP),
        ({"safety": 3}, 100),
    ],
)
def test_score_uses_the_weights(monkeypatch, levels, score):
    weights = {"location": 5, "people": 4, "dispatch": 10, "contact": 1}
    monkeypatch.setattr(grading, "WEIGHTS", dict.fromkeys(CHECKLIST, 0) | weights)
    assert calculate_score(dict.fromkeys(CHECKLIST, 5) | levels) == score
