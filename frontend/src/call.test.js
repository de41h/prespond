import assert from "node:assert/strict";
import { afterEach, beforeEach, mock, test } from "node:test";
import { PipecatClient } from "@pipecat-ai/client-js";
import { WavMediaManager, WebSocketTransport } from "@pipecat-ai/websocket-transport";
import { openLine } from "./call.js";

const LOUD = new Int16Array(512).fill(8192).buffer;
const SILENT = new ArrayBuffer(1024);

let speaker, media, listen, sent, voices, played, ended, allowed, callbacks, disconnects;

class Speaker {
  currentTime = 10;
  state = "running";
  constructor() { speaker = this; }
  resume() {}
  async close() { this.state = "closed"; }
}
class Gain {
  connected = true;
  connect() {}
  disconnect() { this.connected = false; }
}
class Sound {
  constructor({ length, sampleRate }) { this.duration = length / sampleRate; }
  copyToChannel(samples) { this.samples = samples; }
}
class Chunk {
  constructor(_, { buffer }) { this.buffer = buffer; }
  connect(voice) { this.voice = voice; }
  start(at) { played.push({ at, voice: this.voice, samples: this.buffer.samples }); }
}

beforeEach(() => {
  [sent, voices, played, ended, allowed, disconnects] = [[], [], [], 0, true, 0];
  Object.assign(globalThis, { window: {}, AudioContext: Speaker, GainNode: Gain, AudioBuffer: Sound, AudioBufferSourceNode: Chunk });
  mock.method(WavMediaManager.prototype, "setUserAudioCallback", function (callback) { [media, listen] = [this, callback]; });
  mock.method(WebSocketTransport.prototype, "handleUserAudioStream", (audio) => sent.push(audio));
  mock.method(WebSocketTransport.prototype, "initialize", (options) => { callbacks = options.callbacks; });
  mock.method(PipecatClient.prototype, "initDevices", async () => {});
  mock.method(PipecatClient.prototype, "disconnect", async () => { disconnects++; });
  mock.getter(PipecatClient.prototype, "isMicEnabled", () => allowed);
});
afterEach(() => {
  mock.restoreAll();
  mock.timers.reset();
});

const open = (pushToTalk = false) => openLine({ pushToTalk, onCaller() {}, onYou() {}, onVoice: (...voice) => voices.push(voice), onEnd: () => ended++ });
const callerSpeaks = (seconds) => media.bufferBotAudio(new Int16Array(24000 * seconds).fill(16384));
const at = (time) => { speaker.currentTime = time; };

function hears() {
  listen(LOUD);
  const audio = sent.at(-1);
  if (audio === LOUD) return true;
  assert.deepEqual(audio, SILENT);
  return false;
}

test("hears you from the start", () => {
  open();
  assert.equal(hears(), true);
});

test("sends silence of the same length, never a gap", () => {
  open(true);
  for (const length of [0, 2, 1024, 4096]) {
    listen(new Int16Array(length / 2).fill(9000).buffer);
    assert.deepEqual(sent.at(-1), new ArrayBuffer(length));
  }
  assert.equal(sent.length, 4);
});

test("doesn't hear the caller's echo at first", () => {
  open();
  callerSpeaks(1);
  for (const [time, heard] of [[10, false], [10.5, false], [11.09, false], [11.29, false], [11.31, true]]) {
    at(time);
    assert.equal(hears(), heard, `at ${time}`);
  }
});

test("counts the whole of the caller's voice towards settling, not the time that passes", () => {
  open();
  callerSpeaks(1);
  at(100);
  callerSpeaks(1);
  assert.equal(hears(), false);
});

test("lets you talk over the caller once the echo has settled", () => {
  open();
  callerSpeaks(3.9);
  assert.equal(hears(), false);
  callerSpeaks(0.1);
  assert.equal(hears(), true);
  at(200);
  callerSpeaks(1);
  assert.equal(hears(), true);
});

test("hears you as soon as the caller is interrupted", () => {
  open();
  callerSpeaks(2);
  assert.equal(hears(), false);
  media.interruptBotAudio();
  assert.equal(hears(), true);
});

test("push to talk hears nothing until you hold", () => {
  const line = open(true);
  assert.equal(hears(), false);
  line.talk(true);
  assert.equal(hears(), true);
  at(1000);
  assert.equal(hears(), true);
});

test("push to talk hears the end of your last word, then stops", () => {
  const line = open(true);
  line.talk(true);
  line.talk(false);
  for (const [time, heard] of [[10, true], [10.19, true], [10.21, false], [60, false]]) {
    at(time);
    assert.equal(hears(), heard, `at ${time}`);
  }
});

test("push to talk can be held again right after letting go", () => {
  const line = open(true);
  for (const on of [true, false, true]) line.talk(on);
  at(20);
  assert.equal(hears(), true);
});

test("push to talk lets you talk over the caller from the start", () => {
  const line = open(true);
  callerSpeaks(1);
  assert.equal(hears(), false);
  line.talk(true);
  assert.equal(hears(), true);
});

test("holding does nothing without push to talk", () => {
  const line = open();
  callerSpeaks(1);
  line.talk(true);
  assert.equal(hears(), false);
  line.talk(false);
  at(20);
  assert.equal(hears(), true);
});

test("shows only the voice that is really sent", () => {
  const line = open(true);
  listen(LOUD);
  line.talk(true);
  listen(LOUD);
  listen(new ArrayBuffer(0));
  assert.deepEqual(voices, [["you", 0], ["you", 0.25], ["you", 0]]);
});

test("shows and plays the caller's voice in order, without gaps", () => {
  open();
  callerSpeaks(1);
  callerSpeaks(0.5);
  at(20);
  callerSpeaks(1);
  assert.deepEqual(voices, Array(3).fill(["caller", 0.5]));
  assert.deepEqual(played.map(({ at }) => at), [10.1, 11.1, 20.1]);
  assert.ok(played[0].samples.every((sample) => sample === 0.5));
});

test("interrupting silences only what the caller was saying", () => {
  open();
  callerSpeaks(1);
  media.interruptBotAudio();
  callerSpeaks(1);
  assert.deepEqual(played.map(({ voice }) => voice.connected), [false, true]);
  assert.equal(played[1].at, 10.1);
});

test("says whether the microphone was allowed", async () => {
  const line = open();
  assert.equal(await line.allowMic(), true);
  allowed = false;
  assert.equal(await line.allowMic(), false);
});

test("hanging up silences the caller and lets go of the line", async () => {
  const line = open();
  callerSpeaks(5);
  await line.hangUp();
  assert.equal(played[0].voice.connected, false);
  assert.equal(disconnects, 1);
});

test("closes the speaker once the caller's last words have played", () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  open();
  callerSpeaks(2);
  callbacks.onDisconnected();
  assert.equal(ended, 1);
  mock.timers.tick(2099);
  assert.equal(speaker.state, "running");
  mock.timers.tick(2);
  assert.equal(speaker.state, "closed");
});
