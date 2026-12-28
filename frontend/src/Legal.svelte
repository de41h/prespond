<script>
  import { onMount } from "svelte";
  import { chosen, day, restoreLanguage, t } from "./i18n.svelte.js";
  import Language from "./Language.svelte";
  import Mark from "./Mark.svelte";
  import Say from "./Say.svelte";

  let { title, children } = $props();

  onMount(restoreLanguage);
  $effect(() => {
    document.title = `${title} | Prespond`;
  });
</script>

<div class="page legal">
  <header><a class="wordmark" href="/"><Mark /> Prespond</a><Language small /></header>
  <main>
    <h1>{title}</h1>
    <p>{t("Last updated {date}", { date: day("2026-12-28T12:00+05:30", { dateStyle: "long" }) })}</p>
    {#if chosen.language !== "en-IN"}<p>{t("This is a translation. If it differs from the English version, the English version applies.")}</p>{/if}
    {@render children()}
    <h2>{t("Contact")}</h2>
    <p><Say text={t("Prespond is run by DE41H. Ask us anything by [opening an issue on GitHub]. Issues are public, so leave out anything private.")} href="https://github.com/de41h/prespond/issues" /></p>
  </main>
  <footer>
    <p><Say text={t("This is practice and never connects to 112. In a real emergency, [call 112].")} href="tel:112" /></p>
    <nav><a href="/">{t("Home")}</a><a href="/privacy">{t("Privacy")}</a><a href="/terms">{t("Terms")}</a></nav>
  </footer>
</div>
