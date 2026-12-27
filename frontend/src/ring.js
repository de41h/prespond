// India's ringing tone: 400 Hz wavering at 25 Hz, 0.4 s on, 0.2 s off, 0.4 s on, 2 s off.
export function startRinging(onRing) {
  const audio = new AudioContext();
  const volume = new GainNode(audio, { gain: 0 });
  const waver = new GainNode(audio, { gain: 0.5 });
  const tone = new OscillatorNode(audio, { frequency: 400 });
  const wobble = new OscillatorNode(audio, { frequency: 25 });
  tone.connect(waver).connect(volume).connect(audio.destination);
  wobble.connect(new GainNode(audio, { gain: 0.5 })).connect(waver.gain);
  tone.start();
  wobble.start();

  const ring = () => {
    for (const start of [0, 0.6]) {
      volume.gain.setTargetAtTime(0.12, audio.currentTime + start, 0.01);
      volume.gain.setTargetAtTime(0, audio.currentTime + start + 0.4, 0.02);
      setTimeout(onRing, start * 1000);
    }
  };
  ring();
  const timer = setInterval(ring, 3000);
  return () => {
    clearInterval(timer);
    audio.close();
  };
}
