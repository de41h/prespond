<script>
  import { onMount } from "svelte";
  import { api } from "./api.js";
  import { day, t } from "./i18n.svelte.js";
  import { kept, refresh } from "./kept.svelte.js";
  import Mark from "./Mark.svelte";
  import Pulse from "./Pulse.svelte";
  import Skeleton from "./Skeleton.svelte";

  let { onproblem } = $props();

  let more = $state([]);
  let page = $state(1);
  let failed = $state(false);
  const calls = $derived(kept.calls && [...kept.calls.items, ...more]);

  onMount(async () => {
    try {
      await refresh("calls");
    } catch (error) {
      failed = true;
      onproblem(error);
    }
  });

  async function loadMore() {
    try {
      const reply = await api(`/attempts?size=24&page=${page + 1}`);
      more.push(...reply.items);
      page = reply.page;
    } catch (error) {
      onproblem(error);
    }
  }
</script>

<div class="desk">
  {#if calls?.length}
    <ul class="list calls">
      {#each calls as { id, title, created_at, score }}
        <li>
          <a class="row" href="#{id}">
            <h2>{t(title)}</h2>
            <time datetime={created_at}>{day(created_at, { day: "numeric", month: "short" })}</time>
            {#if score === null}
              <small>{t("Not graded yet")}</small>
            {:else}
              <Pulse screen="result" {score} />
              <span class="visually-hidden">{t("{score} out of 100", { score })}</span>
              <b aria-hidden="true">{score}</b>
            {/if}
          </a>
        </li>
      {/each}
    </ul>
    {#if page < kept.calls.pages}<button type="button" class="action plain" onclick={loadMore}>{t("Load more")}</button>{/if}
  {:else if calls}
    <div class="empty">
      <Mark />
      <p>{t("You haven’t taken a call yet. Pick your first one, and your score will show up here.")}</p>
      <a class="action" href="#scenarios">{t("Take a call")}</a>
    </div>
  {:else if !failed}
    <Skeleton />
  {/if}
</div>
