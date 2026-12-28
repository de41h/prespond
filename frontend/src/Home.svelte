<script>
  import { CHECKLIST } from "./checklist.js";
  import Face from "./Face.svelte";
  import { LANGUAGES } from "./languages.js";
</script>

<div class="review">
  <section>
    <h2>How a call goes</h2>
    <ol class="steps">
      <li><h3>It rings</h3><p>Pick an emergency, from a stray dog bite to a crash on the highway, or let Prespond surprise you.</p></li>
      <li><h3>You talk</h3><p>The caller is scared, leaves things out and reacts to what you say. Calm them down, find out what happened and send help.</p></li>
      <li><h3>You see what you missed</h3><p>You get a score, the moments that helped, what the caller still needed and what to say next time.</p></li>
    </ol>
  </section>

  <section>
    <h2>What it sounds like</h2>
    <div class="sample">
      <p class="caller"><Face who="caller" /><span>Caller</span> Please come fast! My father fell and he isn’t getting up!</p>
      <p class="you"><Face who="you" /><span>You</span> I’m here to help. Where are you right now?</p>
      <p class="caller"><Face who="caller" /><span>Caller</span> At home… near the old bus stand, the blue building.</p>
      <p class="you"><Face who="you" /><span>You</span> Is he awake? Is he breathing normally?</p>
    </div>
  </section>

  <section>
    <h2>What you’re graded on</h2>
    <div>
      <ul class="columns">
        {#each Object.values(CHECKLIST) as label}<li>{label}</li>{/each}
      </ul>
      <p>First aid advice is checked against published guidance. Unsafe advice caps your score.</p>
    </div>
  </section>

  <section>
    <h2>In {Object.keys(LANGUAGES).length} languages</h2>
    <ul class="languages">
      {#each Object.entries(LANGUAGES) as [code, [name]] (code)}<li lang={code}>{name}</li>{/each}
    </ul>
  </section>

  <section>
    <h2>Add your own emergencies</h2>
    <p>Write a scenario and keep it to yourself, or share it in the marketplace for others to add to theirs.</p>
  </section>

  <section>
    <h2>Only practice</h2>
    <p>Prespond is for new call takers, volunteers and anyone who wants to stay calm under pressure. It doesn’t replace official operator training.</p>
  </section>
</div>
