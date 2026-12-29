<script>
  import Face from "./Face.svelte";
  import { t } from "./i18n.svelte.js";
</script>

<section class="sample">
  <h2>{t("What it sounds like")}</h2>
  <p class="caller"><Face who="caller" /><span>{t("Caller")}</span> {t("Please come fast! My father fell and he isn’t getting up!")}</p>
  <p class="you"><Face who="you" /><span>{t("You")}</span> {t("I’m here to help. Where are you right now?")}</p>
  <p class="caller"><Face who="caller" /><span>{t("Caller")}</span> {t("At home… near the old bus stand, the blue building.")}</p>
  <p class="you"><Face who="you" /><span>{t("You")}</span> {t("Is he awake? Is he breathing normally?")}</p>
</section>
