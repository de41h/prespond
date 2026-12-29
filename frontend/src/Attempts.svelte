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
      const reply = await api(`/attempts?size=24&page=${wanted}`);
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
    <ul class="cards">
      {#each calls as { id, title, created_at, score }}
        <li>
          <a href="#{id}">
            <div>
              <h2>{t(title)}</h2>
              <time datetime={created_at}>{day(created_at, { day: "numeric", month: "short" })}</time>
            </div>
            <span class="visually-hidden">{score === null ? t("Not graded yet") : t("{score} out of 100", { score })}</span>
            <b aria-hidden="true">{score ?? "–"}</b>
          </a>
        </li>
      {/each}
    </ul>
    {#if page < pages}<button type="button" class="action plain" onclick={() => load(page + 1)}>{t("Load more")}</button>{/if}
  {:else if calls}
    <div class="empty">
      <Mark />
      <p><Say text={t("You haven’t taken a call yet. [Pick your first one], and your score will show up here.")} href="#scenarios" /></p>
    </div>
  {:else if calls === undefined}
    <Skeleton cards />
  {/if}
</div>
