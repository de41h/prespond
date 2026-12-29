<script>
  import { level } from "./i18n.svelte.js";

  let { difficulty, id } = $props();

  const count = $derived({ easy: 1, medium: 2, hard: 3 }[difficulty]);
</script>

<span class="stars" {id} role="img" aria-label={level(difficulty)} title={level(difficulty)}>
  {#each [1, 2, 3] as star}
    <svg viewBox="0 0 24 24" class:full={star <= count}><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4-5.7-3.1-5.7 3.1 1.2-6.4L2.8 9.5l6.4-.8z" /></svg>
  {/each}
</span>
