import { PipecatClient } from "@pipecat-ai/client-js";
import { WavMediaManager, WebSocketTransport } from "@pipecat-ai/websocket-transport";

const SAMPLE_RATE = 16000;
const CALLER_RATE = 24000;
const HEAD_START = 0.1;
const ECHO_TAIL = 0.2;
const SETTLING = 4;
const LAST_WORD = 0.2;

function loudness(audio) {
  const samples = audio instanceof Int16Array ? audio : new Int16Array(audio);
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.sqrt(sum / (samples.length || 1)) / 32768;
}

export function openLine({ pushToTalk, onCaller, onYou, onVoice, onEnd }) {
  const media = new WavMediaManager(512, SAMPLE_RATE);
  const transport = new WebSocketTransport({ mediaManager: media, recorderSampleRate: SAMPLE_RATE });

  // Firefox only cancels echo from audio played at the device's own rate, so Pipecat's 24 kHz player leaks into the mic.
  const speaker = new AudioContext();
  let voice, endsAt, awake;
  let heard = 0;
  let talkUntil = 0;
  media.interruptBotAudio = async () => {
    voice?.disconnect();
    voice = new GainNode(speaker);
    voice.connect(speaker.destination);
    endsAt = 0;
  };
  media.interruptBotAudio();
  media.bufferBotAudio = (audio) => {
    onVoice("caller", loudness(audio));
    const buffer = new AudioBuffer({ length: audio.length, sampleRate: CALLER_RATE });
    buffer.copyToChannel(Float32Array.from(audio, (sample) => sample / 32768), 0);
    const chunk = new AudioBufferSourceNode(speaker, { buffer });
    chunk.connect(voice);
    // Audio arrives no faster than it plays, so after a silence start late enough to ride out network delays.
    if (endsAt < speaker.currentTime) endsAt = speaker.currentTime + HEAD_START;
    chunk.start(endsAt);
    endsAt += buffer.duration;
    heard += buffer.duration;
  };

  media.setUserAudioCallback((audio) => {
    // Echo cancelling takes a few seconds of the caller's voice to adapt, so until then don't listen while they speak.
    const echoing = heard < SETTLING && speaker.currentTime < endsAt + ECHO_TAIL;
    const listening = pushToTalk ? speaker.currentTime < talkUntil : !echoing;
    const mic = listening ? audio : new ArrayBuffer(audio.byteLength);
    onVoice("you", loudness(mic));
    transport.handleUserAudioStream(mic);
  });

  const client = new PipecatClient({
    transport,
    callbacks: {
      onBotOutput: ({ segment_id, text }) => onCaller(segment_id, text),
      onUserInput: ({ text, final }) => onYou(text, final),
      onDisconnected: () => {
        const unplayed = Math.max(0, endsAt - speaker.currentTime);
        setTimeout(() => speaker.close().catch(() => {}), unplayed * 1000);
        awake?.then((lock) => lock?.release());
        onEnd();
      },
    },
  });

  return {
    async allowMic() {
      await client.initDevices();
      return client.isMicEnabled;
    },
    connect(id, language) {
      const url = new URL(`/api/attempts/${id}/call?language=${language}`, location.href);
      url.protocol = url.protocol.replace("http", "ws");
      speaker.resume();
      awake = navigator.wakeLock?.request("screen").catch(() => {});
      return client.connect({ wsUrl: url.href });
    },
    // People let go a moment early, so keep listening for the end of their last word.
    talk(on) {
      talkUntil = on ? Infinity : speaker.currentTime + LAST_WORD;
    },
    hangUp() {
      media.interruptBotAudio();
      return client.disconnect();
    },
  };
}
