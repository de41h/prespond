<script>
  import { chosen, speak, t } from "./i18n.svelte.js";
  import { LANGUAGES } from "./languages.js";

  let { small = false, label = t("Language for the app and the caller") } = $props();

  function choose(language) {
    localStorage.language = language;
    speak(language);
  }
</script>

<label class={["field", { small }]}>
  <span class:visually-hidden={small}>{label}</span>
  <select name="language" bind:value={() => chosen.language, choose} style:--script="var(--anek-{LANGUAGES[chosen.language][1]})">
    {#each Object.entries(LANGUAGES) as [code, [name]] (code)}
      <option value={code} lang={code}>{name}</option>
    {/each}
  </select>
</label>
