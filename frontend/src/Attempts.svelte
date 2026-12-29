<script>
  import { onMount } from "svelte";
  import { api } from "./api.js";
  import { day, t } from "./i18n.svelte.js";
  import Mark from "./Mark.svelte";
  import Say from "./Say.svelte";
  import Skeleton from "./Skeleton.svelte";

  let { onproblem } = $props();

  let calls = $state();
  let page = $state(1);
  let pages = $state(1);

  onMount(() => load(1));

  async function load(wanted) {
    try {
      const reply = await api(`/attempts?size=20&page=${wanted}`);
      calls = [...(calls ?? []), ...reply.items];
      ({ page, pages } = reply);
    } catch (error) {
      calls ??= null;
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
            <span>{t(title)}</span>
            <time datetime={created_at}>{day(created_at, { day: "numeric", month: "short" })}</time>
            {#if score === null}<small>{t("Not graded yet")}</small>{:else}<span class="visually-hidden">{t("{score} out of 100", { score })}</span><b aria-hidden="true">{score}</b>{/if}
          </a>
        </li>
      {/each}
    </ul>
    {#if page < pages}<button type="button" class="quiet" onclick={() => load(page + 1)}>{t("Show older attempts")}</button>{/if}
  {:else if calls}
    <div class="empty">
      <Mark />
      <p><Say text={t("You haven’t taken a call yet. [Pick your first one], and your score will show up here.")} href="#scenarios" /></p>
    </div>
  {:else if calls === undefined}
    <Skeleton />
  {/if}
</div>
