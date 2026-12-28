<script>
  import { LANGUAGES } from "./languages.js";

  let { language = $bindable() } = $props();
</script>

<label class="field">
  You and the caller speak
  <select name="language" bind:value={language} onchange={() => (localStorage.language = language)} style:--script="var(--anek-{LANGUAGES[language][1]})">
    {#each Object.entries(LANGUAGES) as [code, [name]] (code)}
      <option value={code} lang={code}>{name}</option>
    {/each}
  </select>
</label>
