<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";
  import Editor from "./Editor.svelte";
  import { chosen, level, t } from "./i18n.svelte.js";
  import { LANGUAGES } from "./languages.js";

  let { user, busy, scenario = $bindable(), onring, onproblem } = $props();

  let scenarios = $state([]);
  let editor;

  const groups = $derived([
    ...["easy", "medium", "hard"].map((name) => [level(name), scenarios.filter((one) => !one.user_id && one.difficulty === name)]),
    [t("Yours"), scenarios.filter((one) => one.user_id === user.id)],
    [t("From the marketplace"), scenarios.filter((one) => one.user_id && one.user_id !== user.id)],
  ]);

  onMount(load);

  async function load() {
    try {
      scenarios = (await every("/scenarios")).filter((one) => !one.user_id || one.user_id === user.id || one.added);
      if (!scenarios.some((one) => one.slug === scenario)) scenario = "";
    } catch (error) {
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
      <label class="pick">
        <input type="radio" name="scenario" value="" bind:group={scenario} />
        <span>{t("Surprise me")}</span>
      </label>
      <div class="groups">
        {#each groups as [name, found] (name)}
          {#if found.length}
            <fieldset>
              <legend>{name}</legend>
              {#each found as one}
                <div class="row">
                  <label class="pick">
                    <input type="radio" name="scenario" value={one.slug} bind:group={scenario} />
                    <span>
                      {one.user_id ? one.title : t(one.title)}
                      {#if one.user_id}<small>{one.user_id === user.id && !one.private ? t("{level}, shared", { level: level(one.difficulty) }) : level(one.difficulty)}</small>{/if}
                    </span>
                  </label>
                  {#if one.user_id === user.id}
                    <button type="button" class="quiet" aria-label={t("Edit {title}", one)} onclick={() => edit(one.slug)}>{t("Edit")}</button>
                  {/if}
                </div>
              {/each}
            </fieldset>
          {/if}
        {/each}
      </div>
      <button type="button" class="quiet" onclick={() => editor.open()}>{t("Write your own scenario")}</button>
    </div>

    <div class="dock">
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
        {:else}
          {t("Prespond picks the emergency for you.")}
        {/if}
      </p>
      <p class="speaks">{t("The caller speaks {language}.", { language: LANGUAGES[chosen.language][0] })} <a href="#settings">{t("Change")}</a></p>
    </div>
  </form>
</div>

<Editor bind:this={editor} onsaved={saved} />
