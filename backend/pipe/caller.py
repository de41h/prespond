import asyncio
import sys
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Literal

from fastapi import WebSocket
from loguru import logger
from pipecat.frames.frames import (
    EndWorkerFrame,
    FunctionCallResultProperties,
    InputAudioRawFrame,
    LLMMessagesAppendFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.llm_service import FunctionCallParams
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import BaseTransport
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams,
    FastAPIWebsocketTransport,
)
from pipecat.turns.user_turn_strategies import ExternalUserTurnStrategies
from pipecat.workers.runner import WorkerRunner

from handlers.grading import read
from models import Message, Transcript
from pipe.languages import LANGUAGES
from settings import settings

logger.configure(handlers=[{"sink": sys.stderr, "level": "INFO"}])

MAX_STALL = 30
MAX_REPLY = 400
ROLES: dict[str, Literal["agent", "user"]] = {"assistant": "agent", "user": "user"}
PICKED_UP = "(The operator has just picked up. Speak first.)"
GONE_SILENT = "(The operator has gone silent. If they already ended the call, use the `end_call` tool and say nothing. Otherwise ask if they are still there.)"


async def end_call(params: FunctionCallParams):
    """Hang up the phone. Use it as soon as the operator says, in any words, that they are leaving or that the call is over."""
    await params.result_callback({"status": "ended"}, properties=FunctionCallResultProperties(run_llm=False))
    await params.llm.push_frame(EndWorkerFrame())


def get_transcript(context: LLMContext) -> Transcript:
    said = [(message["role"], message.get("content")) for message in context.get_messages() if isinstance(message, dict)]
    return Transcript(messages=[Message(role=ROLES[role], content=words) for role, words in said if role in ROLES and isinstance(words, str)])


def make_transport(websocket: WebSocket) -> BaseTransport:
    return FastAPIWebsocketTransport(
        websocket,
        FastAPIWebsocketParams(audio_in_enabled=True, audio_out_enabled=True, serializer=ProtobufFrameSerializer()),
    )


async def run_call(transport: BaseTransport, scene: str, difficulty: str, language: str, max_seconds: float, save: Callable[[Transcript], Awaitable[None]]) -> Transcript:
    api_key = settings.sarvam_api_key
    language_name, voice = LANGUAGES[language]
    prompt = read("call").replace("@difficulty", difficulty).replace("@prompt", scene.replace("<", "("))
    prompt += f"\n# Language\n- Speak {language_name} the way people really talk, in its own script.\n"

    stt = SarvamRealtimeSTTService(
        api_key=api_key,
        prefix_padding_ms=500,
        settings=SarvamRealtimeSTTService.Settings(model="saaras:v4", language=Language(language), stream_type="fast", silence_duration_ms=800),
    )
    llm = SarvamLLMService(
        api_key=api_key,
        settings=SarvamLLMService.Settings(model="sarvam-105b-conversations", system_instruction=prompt, max_tokens=MAX_REPLY),
        retry_on_timeout=True,
    )
    tts = SarvamTTSService(
        api_key=api_key,
        settings=SarvamTTSService.Settings(model="bulbul:v4-flash", voice=voice, language=Language(language), min_buffer_size=30),
    )
    context = LLMContext(tools=[end_call])
    user, assistant = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(user_turn_strategies=ExternalUserTurnStrategies(), user_idle_timeout=12, user_turn_stop_timeout=3),
    )
    pipeline = Pipeline([transport.input(), stt, user, llm, tts, transport.output(), assistant])
    worker = PipelineWorker(pipeline, idle_timeout_secs=MAX_STALL)
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)

    broken, quiet = asyncio.Event(), asyncio.Event()
    quiet.set()

    async def cue(text: str):
        await worker.queue_frame(LLMMessagesAppendFrame([{"role": "developer", "content": text}], run_llm=True))

    async def hang_up(after: float = 0):
        await asyncio.sleep(after)
        if not quiet.is_set():
            one_second_pause = InputAudioRawFrame(bytes(32000), 16000, 1)
            await worker.queue_frame(one_second_pause)
            with suppress(TimeoutError): await asyncio.wait_for(quiet.wait(), 2)
        await runner.cancel()

    @transport.event_handler("on_client_connected")
    async def on_client_connected(*_): await cue(PICKED_UP)

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(*_): await hang_up()

    @user.event_handler("on_user_turn_started")
    async def on_user_turn_started(*_): quiet.clear()

    @user.event_handler("on_user_turn_stopped")
    async def on_user_turn_stopped(*_):
        quiet.set()
        await save(get_transcript(context))

    @user.event_handler("on_user_turn_idle")
    async def on_user_turn_idle(*_): await cue(GONE_SILENT)

    @worker.event_handler("on_idle_timeout")
    async def on_idle_timeout(*_): broken.set()

    @worker.event_handler("on_pipeline_error")
    async def on_pipeline_error(_, error):
        reconnecting = error.processor is tts and tts.is_usable and not quiet.is_set()
        if (error.processor in (llm, tts) and not reconnecting) or not stt.is_usable:
            broken.set()
            await worker.stop_when_done()

    timer = asyncio.create_task(hang_up(max_seconds))
    try: await runner.run()
    finally: timer.cancel()
    transcript = get_transcript(context)
    heard = any(message.role == "user" for message in transcript.messages)
    return transcript if heard or not broken.is_set() else Transcript(messages=[])
