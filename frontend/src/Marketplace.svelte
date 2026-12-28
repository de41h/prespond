<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";
  import { level, t } from "./i18n.svelte.js";
  import Say from "./Say.svelte";

  let { user, onproblem } = $props();

  let scenarios = $state();
  let busy = $state(false);

  onMount(async () => {
    try {
      scenarios = (await every("/scenarios")).filter((one) => one.user_id && one.user_id !== user.id);
    } catch (error) {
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
    <ul class="list">
      {#each scenarios as one}
        <li>
          <span>{one.title}<small>{level(one.difficulty)}</small></span>
          <button type="button" class="action small" class:plain={one.added} aria-label={one.added ? t("Remove {title}", one) : t("Add {title}", one)} disabled={busy} onclick={() => toggle(one)}>
            {one.added ? t("Remove") : t("Add")}
          </button>
        </li>
      {/each}
    </ul>
  {:else if scenarios}
    <p><Say text={t("Nobody else has shared a scenario yet. [Write one] and share it to be the first.")} href="#scenarios" /></p>
  {/if}
</div>
