<script>
  let { cards = false } = $props();
</script>

<div class={cards ? "cards" : "list"} aria-hidden="true">
  {#each { length: cards ? 12 : 16 }}<div class="skeleton"></div>{/each}
</div>
