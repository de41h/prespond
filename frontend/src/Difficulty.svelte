<script>
  import { level } from "./i18n.svelte.js";

  let { difficulty, id } = $props();

  // The harder the caller, the more of the line panics.
  const spikes = $derived({ easy: 1, medium: 2, hard: 3 }[difficulty]);
</script>

<span class="difficulty" {id}>
  <svg viewBox="0 0 54 20" aria-hidden="true">
    <path d="M{1 + spikes * 17} 10H53" />
    <path class="panic" d="M1 10{"l4-8 6 16 4-8h3".repeat(spikes)}" />
  </svg>
  {level(difficulty)}
</span>
