<script>
  // Turns the [bracketed] part of the text into a link.
  let { text, href } = $props();
  const [before, link, after] = $derived(text.split(/[[\]]/));
</script>

{before}<a {href}>{link}</a>{after}
