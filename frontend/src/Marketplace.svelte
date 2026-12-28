<script>
  import { onMount } from "svelte";
  import { api, every } from "./api.js";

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
    <p>Scenarios other people have shared. Add one, and it shows up with your own under Scenarios.</p>
    <ul class="list">
      {#each scenarios as one}
        <li>
          <span>{one.title}<small>{one.difficulty}</small></span>
          <button type="button" class="action small" class:plain={one.added} aria-label="{one.added ? 'Remove' : 'Add'} {one.title}" disabled={busy} onclick={() => toggle(one)}>
            {one.added ? "Remove" : "Add"}
          </button>
        </li>
      {/each}
    </ul>
  {:else if scenarios}
    <p>Nobody else has shared a scenario yet. <a href="#scenarios">Write one</a> and share it to be the first.</p>
  {/if}
</div>
