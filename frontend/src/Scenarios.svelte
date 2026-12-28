<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";
  import Editor from "./Editor.svelte";
  import { LANGUAGES } from "./languages.js";

  let { user, busy, language, scenario = $bindable(), onring, onproblem } = $props();

  let scenarios = $state([]);
  let editor;

  const groups = $derived([
    ...["Easy", "Medium", "Hard"].map((name) => [name, scenarios.filter((one) => !one.user_id && one.difficulty === name.toLowerCase())]),
    ["Yours", scenarios.filter((one) => one.user_id === user.id)],
    ["From the marketplace", scenarios.filter((one) => one.user_id && one.user_id !== user.id)],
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
        <span>Surprise me</span>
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
                      {one.title}
                      {#if one.user_id}<small>{one.difficulty}{one.user_id === user.id && !one.private ? ", shared" : ""}</small>{/if}
                    </span>
                  </label>
                  {#if one.user_id === user.id}
                    <button type="button" class="quiet" aria-label="Edit {one.title}" onclick={() => edit(one.slug)}>Edit</button>
                  {/if}
                </div>
              {/each}
            </fieldset>
          {/if}
        {/each}
      </div>
      <button type="button" class="quiet" onclick={() => editor.open()}>Write your own scenario</button>
    </div>

    <div class="dock">
      <button class="action" disabled={busy}>Ring me</button>
      <p class="stats" role="status">
        {#if scenario}
          {#await api(`/scenarios/${scenario}`) then { players, average_score }}
            {#if players}
              {players} {players === 1 ? "person has" : "people have"} finished this call, scoring {average_score} on average.
            {:else}
              Nobody has finished this call yet.
            {/if}
          {:catch}{/await}
        {:else}
          Prespond picks the emergency for you.
        {/if}
      </p>
      <p class="speaks">The caller speaks <b lang={language}>{LANGUAGES[language][0]}</b>. <a href="#settings">Change</a></p>
    </div>
  </form>
</div>

<Editor bind:this={editor} onsaved={saved} />
