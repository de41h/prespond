import asyncio
import signal
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from openai import APIStatusError
from openai.types.chat import ChatCompletionChunk
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InputAudioRawFrame,
    ProposedUserStartedSpeakingFrame,
    ProposedUserStoppedSpeakingFrame,
    TranscriptionFrame,
)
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
NOTHING = Transcript(messages=[])
WHERE = Message(role="user", content="Where are you?")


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
    fake = SimpleNamespace(sent=[], prompts=[], models=[], speech={})
    fake.hang_up, fake.stalled, fake.down = False, False, None

    async def get_chat_completions(self, context):
        fake.sent.append(list(context.get_messages()))
        fake.prompts.append(self._settings.system_instruction)
        fake.models.append(self._settings.model)
        fake.retries = self._retry_on_timeout
        if fake.down:
            answer = httpx2.Response(fake.down, request=httpx2.Request("POST", "http://x"))
            raise APIStatusError("no", response=answer, body=None)
        if fake.stalled:
            await asyncio.sleep(60)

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
        try:
            assert (await asyncio.wait({call}, timeout=6))[0]
        finally:
            call.cancel()
        return call.result()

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
def stay_silent(monkeypatch):
    params = caller.LLMUserAggregatorParams

    def impatient(**options):
        assert options["user_idle_timeout"]
        options["user_idle_timeout"] = 0.2
        return params(**options)

    monkeypatch.setattr(caller, "LLMUserAggregatorParams", impatient)

    async def stay_silent(transport):
        for frame in (BotStartedSpeakingFrame(), BotStoppedSpeakingFrame()):
            await transport.output().push_frame(frame, FrameDirection.UPSTREAM)
        await asyncio.sleep(0.8)

    return stay_silent


async def test_silent_operator_is_asked_if_they_are_there(play, fake, stay_silent):
    async def then(transport):
        await stay_silent(transport)
        await hang_up(transport)

    said = await play(then)
    cue = fake.sent[1][-1]["content"]
    assert "gone silent" in cue and f"`{caller.end_call.__name__}`" in cue
    assert {message.role for message in said.messages} == {"agent"}


async def test_caller_can_hang_up_after_a_silence(play, fake, stay_silent):
    async def then(transport):
        fake.hang_up = True
        await stay_silent(transport)

    await play(then)
    assert len(fake.sent) == 2


async def start_talking(fake):
    listener = fake.speech["SarvamRealtimeSTTService"]
    await listener.broadcast_frame(ProposedUserStartedSpeakingFrame)
    await asyncio.sleep(0.1)


async def stop_talking(fake):
    listener = fake.speech["SarvamRealtimeSTTService"]
    await listener.broadcast_frame(ProposedUserStoppedSpeakingFrame)
    words = TranscriptionFrame(WHERE.content, "", "", finalized=True)
    await listener.push_frame(words)


@pytest.mark.parametrize(
    ("name", "permanent"),
    [
        ("SarvamRealtimeSTTService", True),
        ("SarvamTTSService", True),
        ("SarvamTTSService", False),
    ],
)
@pytest.mark.parametrize("heard", [True, False])
async def test_call_ends_if_speech_stops_working(play, fake, name, permanent, heard):
    async def break_speech(transport):
        if heard:
            await start_talking(fake)
            await stop_talking(fake)
            await asyncio.sleep(0.3)
        await fake.speech[name].push_error("no", force_treat_as_permanent=permanent)

    said = await play(break_speech)
    assert said == NOTHING if not heard else WHERE in said.messages


async def test_call_survives_a_blip_in_listening(play, fake):
    async def blip(transport):
        await fake.speech["SarvamRealtimeSTTService"].push_error("no")
        await asyncio.sleep(0.2)
        await start_talking(fake)
        await stop_talking(fake)
        await asyncio.sleep(0.3)
        await hang_up(transport)

    said = await play(blip)
    assert said.messages == [*OPENING.messages, WHERE, *OPENING.messages]


async def test_call_survives_a_failed_reconnect_while_interrupted(play, fake):
    async def interrupt(transport):
        await start_talking(fake)
        await fake.speech["SarvamTTSService"].push_error("no")
        await asyncio.sleep(0.2)
        await stop_talking(fake)
        await asyncio.sleep(0.3)
        await hang_up(transport)

    said = await play(interrupt)
    assert said.messages == [*OPENING.messages, WHERE, *OPENING.messages]


async def test_call_ends_if_speech_is_gone_while_interrupted(play, fake):
    async def interrupt(transport):
        await start_talking(fake)
        speaker = fake.speech["SarvamTTSService"]
        await speaker.push_error("no", force_treat_as_permanent=True)

    assert await play(interrupt) == NOTHING


@pytest.mark.parametrize("heard", [True, False])
async def test_call_ends_if_the_caller_never_answers(play, fake, monkeypatch, heard):
    monkeypatch.setattr(caller, "MAX_STALL", 2)
    fake.stalled = not heard

    async def then(transport):
        fake.stalled = True
        if heard:
            await start_talking(fake)
            await stop_talking(fake)

    said = await play(then)
    assert said.messages == ([*OPENING.messages, WHERE] if heard else [])


@pytest.mark.parametrize("status", [402, 403, 429, 500])
async def test_call_ends_if_the_caller_cannot_reply(play, fake, status):
    async def then(transport):
        fake.down = status
        await start_talking(fake)
        await stop_talking(fake)

    assert (await play(then)).messages == [*OPENING.messages, WHERE]


async def test_call_that_never_starts_can_be_tried_again(play, fake):
    fake.down = 500
    assert await play() == NOTHING


@pytest.mark.parametrize("time_up", [True, False])
async def test_last_words_are_kept_at_the_end(play, fake, time_up):
    replies = []

    async def then(transport):
        listener = fake.speech["SarvamRealtimeSTTService"]
        listen = listener.process_frame

        async def reply():
            await asyncio.sleep(0.3)
            await stop_talking(fake)

        async def hear_the_pause(frame, direction):
            await listen(frame, direction)
            if isinstance(frame, InputAudioRawFrame) and not any(frame.audio):
                replies.append(asyncio.create_task(reply()))

        listener.process_frame = hear_the_pause
        await start_talking(fake)
        if not time_up:
            await hang_up(transport)

    said = await play(then, max_seconds=2 if time_up else 60)
    assert said.messages[:2] == [*OPENING.messages, WHERE]
    assert len(replies) == 1


@pytest.mark.parametrize("talked", [True, False])
async def test_quiet_operator_hangs_up_at_once(play, fake, talked):
    left = []

    async def then(transport):
        if talked:
            await start_talking(fake)
            await stop_talking(fake)
            await asyncio.sleep(0.3)
        left.append(time.monotonic())
        await hang_up(transport)

    await play(then)
    assert time.monotonic() - left[0] < 1


async def test_call_leaves_ctrl_c_to_the_server(play):
    before = signal.getsignal(signal.SIGINT)
    during = []

    async def then(transport):
        during.append(signal.getsignal(signal.SIGINT))
        await hang_up(transport)

    await play(then)
    assert during == [before]


async def test_hanging_up_does_not_wait_forever_for_last_words(play, fake):
    async def then(transport):
        await start_talking(fake)
        await hang_up(transport)

    assert await asyncio.wait_for(play(then), 5) == OPENING


async def test_time_running_out_while_closing_keeps_the_transcript(play, monkeypatch):
    async def slow_cleanup(self):
        await asyncio.sleep(2)

    monkeypatch.setattr(PassThrough, "cleanup", slow_cleanup)
    assert await play(hang_up, max_seconds=2) == OPENING


async def test_stalled_replies_are_retried(play, fake):
    await play(hang_up)
    assert fake.retries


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
    assert caller.get_transcript(LLMContext()) == NOTHING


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
