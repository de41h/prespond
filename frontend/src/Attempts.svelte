<script>
  import { onMount } from "svelte";
  import { api } from "./api.js";

  let { onproblem } = $props();

  let calls = $state();
  let page = $state(1);
  let pages = $state(1);

  const day = (date) => new Date(date).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

  onMount(() => load(1));

  async function load(wanted) {
    try {
      const reply = await api(`/attempts?size=20&page=${wanted}`);
      calls = [...(calls ?? []), ...reply.items];
      ({ page, pages } = reply);
    } catch (error) {
      onproblem(error);
    }
  }
</script>

<div class="desk">
  {#if calls?.length}
    <ul class="list">
      {#each calls as { id, title, created_at, score }}
        <li>
          <a href="#{id}">
            <span>{title}</span>
            <time datetime={created_at}>{day(created_at)}</time>
            {#if score === null}<small>Not graded yet</small>{:else}<b>{score}<span class="visually-hidden"> out of 100</span></b>{/if}
          </a>
        </li>
      {/each}
    </ul>
    {#if page < pages}<button type="button" class="quiet" onclick={() => load(page + 1)}>Show older attempts</button>{/if}
  {:else if calls}
    <p>You haven’t taken a call yet. <a href="#scenarios">Pick your first one</a>, and your score will show up here.</p>
  {/if}
</div>
