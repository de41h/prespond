<script>
  import Language from "./Language.svelte";

  let { language = $bindable(), onsignout } = $props();
</script>

<div class="desk settings">
  <Language bind:language />
  <button type="button" class="action" onclick={onsignout}>Sign out</button>
</div>
