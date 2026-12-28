<script>
  import { tick } from "svelte";
  import Language from "./Language.svelte";

  let { step = $bindable(), language = $bindable(), ondone } = $props();

  const STEPS = [
    ["You are the 112 operator.", "Your phone rings, and someone is panicking. The caller is AI, and Prespond never connects to the real 112."],
    ["Ask, then send help.", "Talk out loud, as you would on a phone. Find out where they are, what happened and who is hurt."],
    ["Speak your own language.", "The caller speaks it too. You can change it later in Settings."],
    ["See what you missed.", "Hang up and you get a score out of 100, with what helped, what didn’t and what to say next time."],
  ];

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
    {#if step === 2}<Language bind:language />{/if}
  </div>
{/key}
<div class="choices">
  {#if step < STEPS.length - 1}
    <button type="button" class="action" onclick={() => go(step + 1)}>Next</button>
  {:else}
    <button type="button" class="action" onclick={ondone}>Get started</button>
  {/if}
  {#if step}<button type="button" class="quiet" onclick={() => go(step - 1)}>Back</button>{/if}
  {#if step < STEPS.length - 1}<button type="button" class="quiet" onclick={ondone}>Skip</button>{/if}
  <span>{step + 1} of {STEPS.length}</span>
</div>
