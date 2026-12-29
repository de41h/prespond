<script>
  import { t } from "./i18n.svelte.js";
  import Legal from "./Legal.svelte";
  import Say from "./Say.svelte";
</script>

<Legal title={t("Privacy policy")}>
  <p>{t("Prespond is a voice app for practising being a 112 operator. This page says what it collects and why.")}</p>

  <h2>{t("What we get from Google")}</h2>
  <p>{t("You sign in with Google so your practice calls stay yours. Google gives us an ID number for your account, and that is all we ask for and keep. We don’t get your name, email address, photo, contacts or files. We use the ID only to sign you in, and never sell it, share it or use it for ads.")}</p>

  <h2>{t("What we keep")}</h2>
  <ul>
    <li>{t("Your Google account ID, your push-to-talk settings, and whether you’ve seen the introduction.")}</li>
    <li>{t("For each practice call: the emergency, when it started and ended, a written transcript, your score and your feedback.")}</li>
    <li>{t("Any practice emergencies you create. If you share one, anyone signed in can play it, and can read what you wrote after they finish.")}</li>
    <li>{t("The shared emergencies you add from the marketplace.")}</li>
    <li>{t("Server logs, which can include technical details and the words said on a call. We use them to fix problems.")}</li>
  </ul>
  <p>{t("We may show how many people played an emergency and their average score, but never who they are.")}</p>

  <h2>{t("Your voice")}</h2>
  <p>{t("Your microphone is on only during a call. Your voice goes through our server to Sarvam AI, which turns it into text. We don’t save the recording. Please don’t say real names, addresses or medical details, because the transcript is kept.")}</p>

  <h2>{t("Who handles it for us")}</h2>
  <ul>
    <li><Say text={t("[Sarvam AI] hears your voice, speaks as the caller, and reads the transcript to grade it and write your feedback.")} href="https://www.sarvam.ai/privacy-policy" /></li>
    <li><Say text={t("[Vercel] hosts the app.")} href="https://vercel.com/legal/privacy-notice" /></li>
    <li><Say text={t("[Neon] stores the database.")} href="https://neon.com/privacy-policy" /></li>
    <li><Say text={t("[Google] handles sign-in.")} href="https://policies.google.com/privacy" /></li>
  </ul>
  <p>{t("We share your data with nobody else, unless the law requires it. Their own policies cover how they handle it.")}</p>

  <h2>{t("Cookies")}</h2>
  <p>{t("We use one cookie, which keeps you signed in for up to 14 days. Your browser also remembers your account ID, your settings, your language and that you’ve seen the introduction. There are no ads, trackers or analytics.")}</p>

  <h2>{t("Seeing or deleting your data")}</h2>
  <p><Say text={t("Your calls are under Attempts, and your scenarios are under Scenarios. You can delete a scenario, or your whole account in Settings. Deleting hides things but doesn’t erase them. When you delete your account, you are signed out, and nobody can see your calls or play your scenarios. We still keep them, and signing in again brings them back. You can also remove Prespond from your [Google account’s connections] at any time.")} href="https://myaccount.google.com/connections" /></p>

  <h2>{t("Under 18")}</h2>
  <p>{t("If you are under 18, ask a parent or guardian before you use Prespond.")}</p>

  <h2>{t("Changes")}</h2>
  <p>{t("If this policy changes, we will update this page and its date.")}</p>
</Legal>
