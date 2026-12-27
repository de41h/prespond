<script>
  import { untrack } from "svelte";
  import { prefersReducedMotion } from "svelte/motion";

  // Sixteen tiles that close into four circles when none of them is turned away.
  let { screen, score = 0 } = $props();

  const SCRAMBLED = [1, 0, 3, 2, 2, 1, 0, 1, 0, 3, 1, 2, 3, 2, 0, 1];
  const FILL_ORDER = [0, 1, 5, 4, 10, 11, 15, 14, 2, 3, 7, 6, 8, 9, 13, 12];
  let turns = $state([...SCRAMBLED]);
  let spoke = 0;

  const corner = (i) => [0, 1, 3, 2][(i % 2) + 2 * (Math.floor(i / 4) % 2)];
  const circle = (i) => Math.floor((i % 4) / 2) + 2 * Math.floor(i / 8);
  const any = (tiles) => tiles[Math.floor(Math.random() * tiles.length)];
  const all = [...turns.keys()];

  export function ring() {
    if (!prefersReducedMotion.current) turns = turns.map((turn) => turn + 1);
  }

  // The caller's voice turns tiles away and yours turns them back.
  export function speak(who) {
    if (prefersReducedMotion.current || performance.now() - spoke < 140) return;
    const away = all.filter((i) => turns[i] % 4);
    const tile = who === "you" ? any(away) : any(all.filter((i) => turns[i] % 4 === 0));
    if (tile === undefined) return;
    spoke = performance.now();
    turns[tile] += who === "you" ? 4 - (turns[tile] % 4) : 1;
  }

  $effect(() => {
    if (screen === "result") {
      const closed = Math.round((score / 100) * 16);
      untrack(() => FILL_ORDER.forEach((i, place) => (turns[i] = Math.ceil(turns[i] / 4) * 4 + (place < closed ? 0 : 1 + (i % 3)))));
    }
    if (prefersReducedMotion.current || !["home", "grading"].includes(screen)) return;
    let beat = 0;
    const timer = setInterval(
      () => {
        if (screen === "home") turns[any(all)] += 1;
        else for (const i of all) if (((i % 4) + Math.floor(i / 4)) % 4 === beat % 4) turns[i] += 1;
        beat++;
      },
      screen === "home" ? 1800 : 260,
    );
    return () => clearInterval(timer);
  });
</script>

<div class="board" aria-hidden="true">
  {#each turns as turn, i (i)}
    <div class="tile circle-{circle(i)}" onpointerenter={() => screen === "home" && (turns[i] += 1)}>
      <div style:transform="rotate({(corner(i) + turn) * 90}deg)"></div>
    </div>
  {/each}
</div>
