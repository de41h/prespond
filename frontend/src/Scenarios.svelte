<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";
  import Editor from "./Editor.svelte";
  import { level, t } from "./i18n.svelte.js";
  import Language from "./Language.svelte";
  import Skeleton from "./Skeleton.svelte";
  import Stars from "./Stars.svelte";

  let { user, busy, scenario = $bindable(), onring, onproblem } = $props();

  let scenarios = $state();
  let filter = $state("all");
  let editor;

  const LEVELS = ["easy", "medium", "hard"];
  const FILTERS = $derived([
    ["all", t("All"), () => true],
    ...LEVELS.map((name) => [name, level(name), (one) => one.difficulty === name]),
    ...[
      ["yours", t("Yours"), (one) => one.user_id === user.id],
      ["added", t("From the marketplace"), (one) => one.user_id && one.user_id !== user.id],
    ].filter(([, , fits]) => scenarios?.some(fits)),
  ]);
  const [current, , fits] = $derived(FILTERS.find(([name]) => name === filter) ?? FILTERS[0]);
  const found = $derived(LEVELS.flatMap((name) => (scenarios ?? []).filter((one) => one.difficulty === name && fits(one))));
  const picked = $derived(scenarios?.find((one) => one.slug === scenario));
  const title = (one) => (one.user_id ? one.title : t(one.title));

  onMount(load);

  async function load() {
    try {
      scenarios = (await every("/scenarios")).filter((one) => !one.user_id || one.user_id === user.id || one.added);
      if (!scenarios.some((one) => one.slug === scenario)) scenario = "";
    } catch (error) {
      scenarios ??= null;
      onproblem(error);
    }
  }

  async function edit(slug) {
    try {
      editor.open(await api(`/scenarios/${slug}`));
    } catch (error) {
      onproblem(error);
    }
  }

  async function saved(slug) {
    scenario = slug;
    await load();
  }
</script>

<div class="desk">
  <form class="picker" onsubmit={onring}>
    <div class="scenarios">
      <div class="filters">
        {#each FILTERS as [name, label] (name)}
          <button type="button" class={["action small", { plain: name !== current }]} aria-pressed={name === current} onclick={() => (filter = name)}>{label}</button>
        {/each}
        <button type="button" class="action" onclick={() => editor.open()}>{t("Write your own scenario")}</button>
      </div>
      {#if scenarios === undefined}
        <Skeleton />
      {:else}
        <div class="list" role="radiogroup" aria-label={t("Scenarios")}>
          {#if current === "all"}
            <div class="row">
              <label class="pick">
                <input type="radio" name="scenario" value="" bind:group={scenario} />
                <span>{t("Random")}</span>
              </label>
            </div>
          {/if}
          {#each found as one (one.slug)}
            <div class="row">
              <label class="pick">
                <input type="radio" name="scenario" value={one.slug} bind:group={scenario} aria-describedby="stars-{one.slug}" />
                <span>{title(one)}{#if one.user_id === user.id && !one.private}<small>{t("Shared")}</small>{/if}</span>
              </label>
              {#if one.user_id === user.id}
                <button type="button" class="action tiny plain" aria-label={t("Edit {title}", one)} onclick={() => edit(one.slug)}>{t("Edit")}</button>
              {/if}
              <Stars difficulty={one.difficulty} id="stars-{one.slug}" />
            </div>
          {/each}
        </div>
      {/if}
    </div>

    <div class="dock">
      <div class="picked">
        <h2>{picked ? title(picked) : t("Random")}</h2>
        {#if picked}<Stars difficulty={picked.difficulty} />{/if}
      </div>
      <Language label={t("Language:")} />
      <button class="action" disabled={busy}>{t("Ring me")}</button>
      <p class="stats" role="status">
        {#if scenario}
          {#await api(`/scenarios/${scenario}`) then { players, average_score }}
            {#if players}
              {players === 1
                ? t("1 person has finished this call, scoring {average_score} on average.", { average_score })
                : t("{players} people have finished this call, scoring {average_score} on average.", { players, average_score })}
            {:else}
              {t("Nobody has finished this call yet.")}
            {/if}
          {:catch}{/await}
        {/if}
      </p>
    </div>
  </form>
</div>

<Editor bind:this={editor} onsaved={saved} />
