<script>
  import { api } from "./api.js";
  import { t } from "./i18n.svelte.js";
  import { keyName } from "./keys.js";
  import Language from "./Language.svelte";

  let { settings = $bindable(), onsignout, ondelete, onproblem } = $props();

  let binding = $state(false);
  let bound = false;

  async function save(change) {
    const before = settings;
    settings = { ...settings, ...change };
    onproblem({ message: "" });
    try {
      await api("/auth/settings", "PUT", settings);
    } catch (error) {
      settings = before;
      onproblem(error);
    }
  }

  function bind(event) {
    if (!binding) return;
    if (event.code === "Tab") return (binding = false);
    event.preventDefault();
    if (event.repeat || !event.code) return;
    binding = false;
    bound = true;
    if (event.code !== "Escape") save({ talk_key: event.code });
  }

  function remove() {
    if (confirm(t("Delete your account? This hides your calls, scores and scenarios. Signing in again brings them back."))) ondelete();
  }

  // Letting go of Space would click the button again.
  function letGo(event) {
    if (bound) event.preventDefault();
    bound = false;
  }
</script>

<svelte:window onkeydown={bind} onkeyup={letGo} />

<div class="desk settings">
  <Language />
  <label class="pick">
    <input type="checkbox" name="push_to_talk" checked={settings.push_to_talk} onchange={(event) => save({ push_to_talk: event.target.checked })} />
    <span>{t("Push to talk")}<small>{t("The caller hears you only while you hold a key or the button on screen. Useful in noisy places.")}</small></span>
  </label>
  {#if settings.push_to_talk}
    <div class="bind">
      <span id="talk-key">{t("Talk key")}</span>
      <button type="button" class={["action small plain", { binding }]} aria-describedby="talk-key" onclick={() => (binding = !binding)}>{binding ? t("Press a key, or Escape to cancel") : keyName(settings.talk_key)}</button>
    </div>
  {/if}
  <div class="choices">
    <button type="button" class="action plain" onclick={onsignout}>{t("Sign out")}</button>
    <button type="button" class="action plain danger" onclick={remove}>{t("Delete my account")}</button>
  </div>
</div>
