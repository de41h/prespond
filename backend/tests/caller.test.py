import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from openai.types.chat import ChatCompletionChunk
from pipecat.frames.frames import BotStartedSpeakingFrame, BotStoppedSpeakingFrame
from pipecat.processors.aggregators.llm_context import LLMContext, LLMSpecificMessage
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import BaseTransport

from handlers.grading import read
from models import Difficulty, Message, Transcript
from pipe import caller
from pipe.languages import LANGUAGES

SCENE = "Your kitchen is on fire."
OPENING = Transcript(messages=[Message(role="agent", content="Help, there's fire!")])


class PassThrough(FrameProcessor):
    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)


class FakeTransport(BaseTransport):
    def __init__(self):
        super().__init__()
        self.ends = PassThrough(), PassThrough()
        self._register_event_handler("on_client_connected")
        self._register_event_handler("on_client_disconnected")

    def input(self):
        return self.ends[0]

    def output(self):
        return self.ends[1]


def chunk(**delta):
    choice = {"index": 0, "delta": delta, "finish_reason": None}
    body = {"id": "1", "object": "chat.completion.chunk", "created": 1}
    return ChatCompletionChunk.model_validate(
        body | {"model": "sarvam-105b-conversations", "choices": [choice]}
    )


@pytest.fixture
def fake(monkeypatch):
    fake = SimpleNamespace(sent=[], prompts=[], models=[], hang_up=False, speech={})

    async def get_chat_completions(self, context):
        fake.sent.append(list(context.get_messages()))
        fake.prompts.append(self._settings.system_instruction)
        fake.models.append(self._settings.model)

        async def reply():
            yield chunk(role="assistant", content="Help, there's fire!")
            if fake.hang_up:
                function = {"name": "end_call", "arguments": "{}"}
                tool = {"index": 0, "id": "1", "type": "function", "function": function}
                yield chunk(tool_calls=[tool])

        return reply()

    monkeypatch.setattr(SarvamLLMService, "get_chat_completions", get_chat_completions)

    def fake_speech(name, service):
        class Speech(PassThrough):
            Settings = service.Settings

            def __init__(self, api_key, settings):
                super().__init__()
                self.settings = settings
                fake.speech[name] = self

        return Speech

    for name in ("SarvamRealtimeSTTService", "SarvamTTSService"):
        monkeypatch.setattr(caller, name, fake_speech(name, getattr(caller, name)))
    return fake


@pytest.fixture
def play(fake):
    async def play(then=None, max_seconds=60, language="hi-IN", scene=SCENE):
        transport = FakeTransport()
        call = asyncio.create_task(
            caller.run_call(transport, scene, "hard", language, max_seconds)
        )
        await asyncio.sleep(0.3)
        await transport._call_event_handler("on_client_connected", None)
        await asyncio.sleep(0.7)
        if then:
            await then(transport)
        return await asyncio.wait_for(call, 10)

    return play


async def hang_up(transport):
    await transport._call_event_handler("on_client_disconnected", None)


async def test_caller_speaks_first_in_character(play, fake):
    assert await play(hang_up, language="ta-IN") == OPENING
    assert "picked up" in fake.sent[0][0]["content"]
    assert SCENE in fake.prompts[0] and "@prompt" not in fake.prompts[0]
    assert "Speak Tamil" in fake.prompts[0]
    assert "# Difficulty: hard" in fake.prompts[0]
    assert fake.models == ["sarvam-105b-conversations"]
    listens = fake.speech["SarvamRealtimeSTTService"].settings
    speaks = fake.speech["SarvamTTSService"].settings
    assert listens.language == speaks.language == Language.TA_IN
    assert speaks.voice == LANGUAGES["ta-IN"][1]


async def test_scene_cannot_fill_in_our_placeholders(play, fake):
    await play(hang_up, scene="Shout @difficulty")
    assert "Shout @difficulty" in fake.prompts[0]


async def test_caller_can_hang_up(play, fake):
    fake.hang_up = True
    assert await play() == OPENING
    assert len(fake.sent) == 1


async def test_long_calls_are_cut_off(play):
    assert await play(max_seconds=2) == OPENING


@pytest.fixture
def prism(monkeypatch):
    prism = SimpleNamespace(answers={}, error=None, delay=0, asked=[])

    async def ask_prism(state, questions):
        prism.asked.append((state, questions))
        await asyncio.sleep(prism.delay)
        if prism.error:
            raise prism.error
        return prism.answers

    monkeypatch.setattr(caller.sarvam, "ask_prism", ask_prism)
    return prism


@pytest.fixture
def stay_silent(monkeypatch):
    params = caller.LLMUserAggregatorParams

    def impatient(**options):
        options["user_idle_timeout"] = 0.2
        return params(**options)

    monkeypatch.setattr(caller, "LLMUserAggregatorParams", impatient)

    async def stay_silent(transport):
        for frame in (BotStartedSpeakingFrame(), BotStoppedSpeakingFrame()):
            await transport.output().push_frame(frame, FrameDirection.UPSTREAM)
        await asyncio.sleep(0.8)

    return stay_silent


async def test_silent_operator_is_asked_if_they_are_there(
    play, fake, prism, stay_silent
):
    prism.answers = {"goodbye": SimpleNamespace(noul=0.5)}

    async def then(transport):
        await stay_silent(transport)
        await hang_up(transport)

    said = await play(then)
    assert "gone silent" in fake.sent[1][-1]["content"]
    assert {message.role for message in said.messages} == {"agent"}


async def test_silence_after_a_goodbye_ends_the_call(play, fake, prism, stay_silent):
    prism.answers = {"goodbye": SimpleNamespace(noul=0.51)}
    assert await play(stay_silent) == OPENING
    assert len(fake.sent) == 1
    assert [state for state, _ in prism.asked] == [OPENING.model_dump()]


@pytest.mark.parametrize("error", [None, HTTPException(502), TimeoutError()])
async def test_call_goes_on_if_prism_cannot_answer(prism, error):
    prism.error = error
    assert not await caller.said_goodbye(OPENING)


async def test_slow_prism_does_not_hold_up_the_call(prism, monkeypatch):
    timeout = asyncio.timeout
    monkeypatch.setattr(caller.asyncio, "timeout", lambda _: timeout(0.05))
    prism.answers, prism.delay = {"goodbye": SimpleNamespace(noul=1)}, 5
    assert not await caller.said_goodbye(OPENING)


@pytest.mark.parametrize("name", ["SarvamRealtimeSTTService", "SarvamTTSService"])
async def test_call_ends_if_speech_stops_working(play, fake, name):
    async def break_speech(transport):
        await fake.speech[name].push_error("no", force_treat_as_permanent=True)

    assert await play(break_speech) == OPENING


def test_transcript_keeps_only_what_was_said():
    context = LLMContext(
        [
            {"role": "developer", "content": "cue"},
            {"role": "assistant", "content": "Help!"},
            {"role": "user", "content": "Where are you?"},
            {"role": "user", "content": [{"type": "text", "text": "parts"}]},
            {"role": "assistant", "tool_calls": []},
            {"role": "tool", "content": "ended", "tool_call_id": "1"},
            LLMSpecificMessage(llm="x", message={}),
        ]
    )
    said = [Message(role="agent", content="Help!")]
    said.append(Message(role="user", content="Where are you?"))
    assert caller.get_transcript(context) == Transcript(messages=said)
    assert caller.get_transcript(LLMContext()) == Transcript(messages=[])


def test_browser_audio_goes_both_ways(monkeypatch):
    transport, socket = MagicMock(), MagicMock()
    monkeypatch.setattr(caller, "FastAPIWebsocketTransport", transport)
    caller.make_transport(socket)
    used, params = transport.call_args.args
    assert used is socket and params.audio_in_enabled and params.audio_out_enabled
    assert isinstance(params.serializer, ProtobufFrameSerializer)


def test_prompt_has_one_place_for_each_detail():
    assert read("call").count("@prompt") == read("call").count("@difficulty") == 1


def test_prompt_covers_every_difficulty_and_names_the_tool():
    assert all(f"- {level}:" in read("call") for level in Difficulty)
    assert f"`{caller.end_call.__name__}`" in read("call")


@pytest.mark.parametrize("code", LANGUAGES)
def test_language_has_a_matching_voice(code):
    name, voice = LANGUAGES[code]
    assert name and Language(code)
    assert voice.split("_")[1] == code[:2]
