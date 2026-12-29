<script>
  import { prefersReducedMotion } from "svelte/motion";

  // The logo's line: jagged ruby for panic, smooth black for calm. Each point has a height from -1 to 1 and a curve from 0 (sharp) to 0.5 (round).
  let { screen, score = 0 } = $props();

  const JAGGED = [0.5, 1, 0.75, 0.35, 0.9, 0.6, 1, 0.45, 0.8];
  let width = $state(0);
  let height = $state(0);
  let panicked = $state("");
  let calm = $state("");
  const step = $derived(Math.max(24, height * 0.3));
  const stroke = $derived(Math.max(2.5, height * 0.055));

  let points = [];
  let drift = 0;
  let shake = 0;
  let count = 0;
  let voice = { who: "", loud: 0 };

  const side = (i) => (i % 2 ? 1 : -1);

  export function ring() {
    shake = 1;
  }

  // The caller's voice draws peaks. Yours draws curves and settles the peaks already there.
  export function speak(who, loud) {
    if (loud > voice.loud) voice = { who, loud };
    if (who === "you") {
      for (const point of points) {
        point.curve += (0.5 - point.curve) * 0.1;
        point.y *= 0.97;
      }
    }
  }

  function aim(i, now, panic) {
    if (screen === "call") return { y: 0, curve: 0.5 };
    if (screen === "ringing") return { y: side(i) * shake * Math.cos(now / 30), curve: 0 };
    if (screen === "grading") return { y: side(i) * (0.4 + 0.35 * Math.sin(now / 260 - i * 0.7)), curve: 0.5 };
    const at = Math.min(0.999, Math.max(0, ((i - 0.5) * step) / width));
    if (screen === "home") {
      const settled = at * at * (3 - 2 * at);
      const swell = 1 + 0.12 * Math.sin(now / 900 - i * 0.6);
      return { y: side(i) * swell * (JAGGED[i % JAGGED.length] * 0.88 * (1 - settled) + 0.3 * settled), curve: at < 0.4 ? 0 : 0.5 };
    }
    if (at < panic) return { y: side(i) * JAGGED[i % JAGGED.length], curve: 0 };
    return { y: side(i) * (0.7 - 0.5 * at), curve: 0.5 };
  }

  function draw() {
    const place = ({ y }, i) => [(i - 0.5 - drift) * step, height / 2 + y * height * 0.36];
    panicked = calm = "";
    for (let i = 1; i < points.length; i++) {
      const [before, point] = [points[i - 1], points[i]];
      const [fromX, fromY] = place(before, i - 1);
      const [x, y] = place(point, i);
      const piece = `M${fromX} ${fromY}C${fromX + before.curve * step} ${fromY} ${x - point.curve * step} ${y} ${x} ${y}`;
      if (point.curve < 0.25) panicked += piece;
      else calm += piece;
    }
  }

  $effect(() => {
    if (!width || !height) return;
    const panic = screen === "result" ? 1 - score / 100 : 0.5;
    points = Array.from({ length: Math.ceil(width / step) + 3 }, (_, i) => points[i] ?? { y: 0, curve: 0.5 });
    if (prefersReducedMotion.current) {
      shake = drift = 0;
      points = points.map((_, i) => aim(i, 0, panic));
      draw();
      return;
    }
    const still = screen === "result";
    let before = performance.now();
    let next = requestAnimationFrame(function frame(now) {
      const passed = Math.min(50, Math.max(0, now - before));
      before = now;
      let moving = !still;
      if (screen === "call") {
        for (drift += passed / 140; drift >= 1; drift--) {
          points.shift();
          points.push({ y: side(count++) * Math.min(1, Math.sqrt(voice.loud) * 2.2), curve: voice.who === "caller" ? 0 : 0.5 });
          voice = { who: "", loud: 0 };
        }
      } else {
        const ease = screen === "ringing" ? 1 : 1 - Math.exp(-passed / 160);
        drift = 0;
        shake *= Math.exp(-passed / 180);
        points.forEach((point, i) => {
          const goal = aim(i, now, panic);
          if (Math.abs(goal.y - point.y) + Math.abs(goal.curve - point.curve) > 0.002) moving = true;
          point.y += (goal.y - point.y) * ease;
          point.curve += (goal.curve - point.curve) * ease;
        });
      }
      draw();
      if (moving) next = requestAnimationFrame(frame);
    });
    return () => cancelAnimationFrame(next);
  });
</script>

<div class="pulse" aria-hidden="true" bind:clientWidth={width} bind:clientHeight={height}>
  <svg stroke-width={stroke}><path d={calm} /><path class="panic" d={panicked} /></svg>
</div>
