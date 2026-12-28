<script>
  // The logo's two halves: jagged for the caller, smooth for you.
  let { who } = $props();
</script>

<svg class="face" viewBox="0 0 40 40" aria-hidden="true">
  <circle cx="20" cy="20" r="20" />
  <path d={who === "you" ? "M10 24C14 13 17 13 20 20S26 27 30 16" : "M10 23 16 13 23 28 30 17"} />
</svg>
