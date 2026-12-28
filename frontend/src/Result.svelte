<script>
  import { CHECKLIST } from "./checklist.js";
  import Face from "./Face.svelte";
  import { t } from "./i18n.svelte.js";

  let { attempt } = $props();

  const { grade, feedback, scenario, transcript } = $derived(attempt);
</script>

{#snippet points(title, items, side)}
  {#if items.length}
    <section class={side}>
      <h2>{title}</h2>
      <ul>
        {#each items as { quote, text }}
          <li>
            {#if quote}<q>{quote}</q>{/if}
            <p>{text}</p>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
{/snippet}

<div class="review">
  <div class="blocks">
    {@render points(t("What helped the caller"), feedback.good, "good")}
    {@render points(t("What the caller still needed"), feedback.bad, "bad")}
  </div>
  {@render points(t("Say this next time"), feedback.tips.map((text) => ({ text })), "tips")}

  <section>
    <h2>{t("How the score adds up")}</h2>
    <dl>
      {#each Object.entries(CHECKLIST) as [key, label] (key)}
        <div>
          <dt id={key}>{t(label)}</dt>
          <dd>
            <div class="meter" role="meter" aria-labelledby={key} aria-valuemin="1" aria-valuemax="5" aria-valuenow={grade.checklist[key]}>
              <div style:transform="scaleX({(grade.checklist[key] - 1) / 4})"></div>
            </div>
          </dd>
        </div>
      {/each}
    </dl>
    {#if grade.checklist.safety <= 2}<p>{t("Unsafe advice caps the score at 40.")}</p>{/if}
  </section>

  <section>
    <details>
      <summary>{t("Read the whole call")}</summary>
      {#each transcript.messages as { role, content }}
        <p class={role === "user" ? "you" : "caller"}><Face who={role === "user" ? "you" : "caller"} /><span>{role === "user" ? t("You") : t("Caller")}</span> {content}</p>
      {/each}
    </details>
    <details>
      <summary>{t("See what the caller knew")}</summary>
      <p class="script">{scenario.prompt}</p>
    </details>
  </section>
</div>
