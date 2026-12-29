<script>
  import { t } from "./i18n.svelte.js";
</script>

<section class="sample">
  <h2>{t("What it sounds like")}</h2>
  <p class="said caller"><span>{t("Caller")}</span> {t("Please come fast! My father fell and he isn’t getting up!")}</p>
  <p class="said"><span>{t("You")}</span> {t("I’m here to help. Where are you right now?")}</p>
  <p class="said caller"><span>{t("Caller")}</span> {t("At home… near the old bus stand, the blue building.")}</p>
  <p class="said"><span>{t("You")}</span> {t("Is he awake? Is he breathing normally?")}</p>
</section>
