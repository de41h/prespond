<script>
  import { tick } from "svelte";
  import { t } from "./i18n.svelte.js";
  import Language from "./Language.svelte";

  let { step = $bindable(), ondone } = $props();

  const STEPS = $derived([
    [t("Speak your own language."), t("The caller speaks it too. You can change it later in Settings.")],
    [t("You are the 112 operator."), t("Your phone rings, and someone is panicking. The caller is AI, and Prespond never connects to the real 112.")],
    [t("Ask, then send help."), t("Talk out loud, as you would on a phone. Find out where they are, what happened and who is hurt.")],
    [t("See what you missed."), t("Hang up and you get a score out of 100, with what helped, what didn’t and what to say next time.")],
  ]);

  async function go(next) {
    step = next;
    await tick();
    document.querySelector("h1").focus({ preventScroll: true });
  }
</script>

{#key step}
  <div class="step">
    <h1 tabindex="-1">{STEPS[step][0]}</h1>
    <p class="lead">{STEPS[step][1]}</p>
    {#if step === 0}<Language />{/if}
  </div>
{/key}
<div class="choices">
  {#if step < STEPS.length - 1}
    <button type="button" class="action" onclick={() => go(step + 1)}>{t("Next")}</button>
  {:else}
    <button type="button" class="action" onclick={ondone}>{t("Get started")}</button>
  {/if}
  {#if step}<button type="button" class="action plain" onclick={() => go(step - 1)}>{t("Back")}</button>{/if}
  {#if step < STEPS.length - 1}<button type="button" class="action plain" onclick={ondone}>{t("Skip")}</button>{/if}
  <span>{t("{step} of {steps}", { step: step + 1, steps: STEPS.length })}</span>
</div>
