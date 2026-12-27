<script>
  let { attempt, onagain } = $props();

  // Same keys as backend/data/checklist.yaml.
  const CHECKLIST = {
    location: "Found out where",
    situation: "Found out what happened",
    people: "Checked who is hurt",
    dispatch: "Sent the right help",
    instructions: "Gave first aid or safety steps",
    contact: "Got a name and number",
    manner: "Stayed calm and polite",
    safety: "Gave only safe advice",
  };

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

<div class="score">
  <h1 tabindex="-1">{scenario.title}</h1>
  <p><strong>{grade.score}</strong> out of 100</p>
</div>

<div class="review">
  {@render points("What helped the caller", feedback.good, "you")}
  {@render points("What the caller still needed", feedback.bad, "caller")}
  {@render points("Say this next time", feedback.tips.map((text) => ({ text })), "you")}

  <section>
    <h2>How the score adds up</h2>
    <dl>
      {#each Object.entries(CHECKLIST) as [key, label] (key)}
        <div>
          <dt id={key}>{label}</dt>
          <dd>
            <div class="meter" role="meter" aria-labelledby={key} aria-valuemin="1" aria-valuemax="5" aria-valuenow={grade.checklist[key]}>
              <div style:transform="scaleX({(grade.checklist[key] - 1) / 4})"></div>
            </div>
          </dd>
        </div>
      {/each}
    </dl>
    {#if grade.checklist.safety <= 2}<p>Unsafe advice caps the score at 40.</p>{/if}
  </section>

  <section>
    <details>
      <summary>Read the whole call</summary>
      {#each transcript.messages as { role, content }}
        <p class={role === "user" ? "you" : "caller"}><span>{role === "user" ? "You" : "Caller"}</span> {content}</p>
      {/each}
    </details>
    <details>
      <summary>See what the caller knew</summary>
      <p class="script">{scenario.prompt}</p>
    </details>
  </section>

  <button type="button" class="action" onclick={onagain}>Take another call</button>
</div>
