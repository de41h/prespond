<script>
  import { CHECKLIST } from "./checklist.js";
  import { t } from "./i18n.svelte.js";
  import { LANGUAGES } from "./languages.js";

  let { action } = $props();
</script>

<div class="sheet">
  <section>
    <h2>{t("How a call goes")}</h2>
    <ol class="steps">
      <li><h3>{t("It rings")}</h3><p>{t("Pick an emergency, from a stray dog bite to a crash on the highway, or let Prespond surprise you.")}</p></li>
      <li><h3>{t("You talk")}</h3><p>{t("The caller is scared, leaves things out and reacts to what you say. Calm them down, find out what happened and send help.")}</p></li>
      <li><h3>{t("You see what you missed")}</h3><p>{t("You get a score, the moments that helped, what the caller still needed and what to say next time.")}</p></li>
    </ol>
  </section>

  <section>
    <h2>{t("What you’re graded on")}</h2>
    <div>
      <ul class="graded">
        {#each Object.values(CHECKLIST) as label}<li>{t(label)}</li>{/each}
      </ul>
      <p class="note">{t("First aid advice is checked against published guidance. Unsafe advice caps your score.")}</p>
    </div>
  </section>

  <section>
    <h2>{t("In {count} languages", { count: Object.keys(LANGUAGES).length })}</h2>
    <ul class="languages">
      {#each Object.entries(LANGUAGES) as [code, [name]] (code)}<li lang={code}>{name}</li>{/each}
    </ul>
  </section>

  <section>
    <h2>{t("Add your own emergencies")}</h2>
    <p>{t("Write a scenario and keep it to yourself, or share it in the marketplace for others to add to theirs.")}</p>
  </section>

  <section>
    <h2>{t("Only practice")}</h2>
    <div>
      <p>{t("Prespond is for new call takers, volunteers and anyone who wants to stay calm under pressure. It doesn’t replace official operator training.")}</p>
      {@render action?.()}
    </div>
  </section>
</div>
