<script>
  import { t } from "./i18n.svelte.js";
  import Legal from "./Legal.svelte";
  import Say from "./Say.svelte";
</script>

<Legal title={t("Terms of service")}>
  <p>{t("By using Prespond, you agree to these terms. If you don’t agree, please don’t use it.")}</p>

  <h2>{t("This is only practice")}</h2>
  <p><Say text={t("Prespond never connects to 112 or any emergency service, and nobody is listening for real emergencies. If you or someone else is in danger, [call 112]. The callers are AI, and the scenarios, people and addresses are made up.")} href="tel:112" /></p>

  <h2>{t("It isn’t training or medical advice")}</h2>
  <p>{t("Prespond doesn’t replace official operator training, a first aid course or a doctor. A score is not a qualification. AI plays the caller and helps grade your call, so it can be wrong.")}</p>

  <h2>{t("Using it fairly")}</h2>
  <ul>
    <li>{t("Don’t use it to break the law, or to harass or deceive anyone.")}</li>
    <li>{t("Don’t share real people’s private details in calls or in emergencies you create.")}</li>
    <li>{t("Don’t try to break it, overload it or get around its limits.")}</li>
  </ul>
  <p>{t("Practice time is limited each day. We may block accounts that break these terms.")}</p>

  <h2>{t("Your account and content")}</h2>
  <p><Say text={t("You sign in with Google, and you are responsible for what happens under your account. What you say and create stays yours. You let us process it to run Prespond, as our [privacy policy] explains. If you make an emergency public, other people can play it.")} href="/privacy" /></p>

  <h2>{t("No guarantees")}</h2>
  <p>{t("Prespond is a free project, provided as it is. It may change, stop working or shut down at any time. As far as the law allows, we aren’t liable for any loss that comes from using it.")}</p>

  <h2>{t("Changes")}</h2>
  <p>{t("If these terms change, we will update this page and its date. Using Prespond after that means you accept the new terms.")}</p>
</Legal>
