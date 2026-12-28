<script>
  import { t } from "./i18n.svelte.js";
  import Mark from "./Mark.svelte";

  let { screen } = $props();

  const TABS = $derived([
    ["home", t("Home"), "M4 11 12 4l8 7M6 9.5V20h12V9.5M10 20v-5h4v5"],
    ["scenarios", t("Scenarios"), "M5 4h4l1.5 5-2.5 1.5a11 11 0 0 0 5.5 5.5L15 13.5l5 1.5v4a1.5 1.5 0 0 1-1.5 1.5A15.5 15.5 0 0 1 3.5 5.5 1.5 1.5 0 0 1 5 4"],
    ["attempts", t("Attempts"), "M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4M12 8v4.5l3 1.5"],
    ["marketplace", t("Marketplace"), "M4 9l1.5-5h13L20 9M4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9M5.5 12.5V20h13v-7.5M10 20v-4h4v4"],
    ["settings", t("Settings"), "M4 7h8M18 7h2M4 17h2M12 17h8M15 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5M9 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5"],
  ]);
  const current = $derived(screen === "result" ? "attempts" : screen);
</script>

<nav class="tabs" aria-label={t("Main")}>
  {#each TABS as [name, label, icon] (name)}
    <a href="#{name}" aria-current={name === current ? "page" : undefined}>
      <i>
        {#if name === "home"}<Mark />{/if}
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>
      </i>
      <span>{label}</span>
    </a>
  {/each}
</nav>
