import { PipecatClient } from "@pipecat-ai/client-js";
import { WavMediaManager, WebSocketTransport } from "@pipecat-ai/websocket-transport";

const SAMPLE_RATE = 16000;

function loudness(audio) {
  const samples = audio instanceof Int16Array ? audio : new Int16Array(audio);
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.sqrt(sum / (samples.length || 1)) / 32768;
}

export function openLine({ onCaller, onYou, onVoice, onEnd }) {
  const media = new WavMediaManager(512, SAMPLE_RATE);
  const transport = new WebSocketTransport({ mediaManager: media, recorderSampleRate: SAMPLE_RATE });

  media.setUserAudioCallback((audio) => {
    onVoice("you", loudness(audio));
    transport.handleUserAudioStream(audio);
  });
  const play = media.bufferBotAudio.bind(media);
  media.bufferBotAudio = (audio, id) => {
    onVoice("caller", loudness(audio));
    return play(audio, id);
  };

  const client = new PipecatClient({
    transport,
    callbacks: {
      onBotOutput: ({ segment_id, text }) => onCaller(segment_id, text),
      onUserInput: ({ text, final }) => onYou(text, final),
      onDisconnected: onEnd,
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
      return client.connect({ wsUrl: url.href });
    },
    hangUp: () => client.disconnect(),
  };
}
