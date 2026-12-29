<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";
  import Editor from "./Editor.svelte";
  import { t } from "./i18n.svelte.js";
  import Mark from "./Mark.svelte";
  import Skeleton from "./Skeleton.svelte";
  import Stars from "./Stars.svelte";

  let { user, onproblem } = $props();

  let scenarios = $state();
  let busy = $state(false);
  let editor;

  onMount(async () => {
    try {
      scenarios = (await every("/scenarios")).filter((one) => one.user_id && one.user_id !== user.id);
    } catch (error) {
      scenarios = null;
      onproblem(error);
    }
  });

  async function toggle(one) {
    busy = true;
    try {
      await api(`/scenarios/${one.slug}/batch`, one.added ? "DELETE" : "PUT");
      one.added = !one.added;
    } catch (error) {
      onproblem(error);
    } finally {
      busy = false;
    }
  }
</script>

<div class="desk">
  {#if scenarios?.length}
    <p>{t("Scenarios other people have shared. Add one, and it shows up with your own under Scenarios.")}</p>
    <ul class="cards">
      {#each scenarios as one}
        <li class={{ added: one.added }}>
          <Stars difficulty={one.difficulty} />
          <h2>{one.title}</h2>
          <button type="button" class="action small" class:plain={one.added} aria-label={one.added ? t("Remove {title}", one) : t("Add {title}", one)} disabled={busy} onclick={() => toggle(one)}>
            {one.added ? t("Remove") : t("Add")}
          </button>
        </li>
      {/each}
    </ul>
  {:else if scenarios}
    <div class="empty">
      <Mark />
      <h2>{t("Be the first to share a scenario")}</h2>
      <p>{t("Write an emergency and share it. Anyone can then add it to their own calls, and theirs will show up here.")}</p>
      <button type="button" class="action" onclick={() => editor.open()}>{t("Write your own scenario")}</button>
    </div>
  {:else if scenarios === undefined}
    <Skeleton cards />
  {/if}
</div>

<Editor bind:this={editor} onsaved={() => (location.hash = "scenarios")} />
