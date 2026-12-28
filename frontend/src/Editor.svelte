<script>
  import { api } from "./api.js";

  let { onsaved } = $props();

  const BLANK = { slug: null, title: "", difficulty: "easy", prompt: "", private: true };
  let dialog;
  let draft = $state({});
  let busy = $state(false);
  let problem = $state("");

  // Closing without saving keeps the draft, so reopening the same scenario brings it back.
  export function open(scenario = BLANK) {
    problem = "";
    if (scenario.slug !== draft.slug) {
      const { slug, title, difficulty, prompt } = scenario;
      draft = { slug, title, difficulty, prompt, private: scenario.private };
    }
    dialog.showModal();
  }

  async function send(method, body) {
    busy = true;
    problem = "";
    try {
      const { slug } = draft;
      const made = await api(slug ? `/scenarios/${slug}` : "/scenarios", method, body);
      draft = {};
      dialog.close();
      onsaved(method === "DELETE" ? "" : (slug ?? made.slug));
    } catch (error) {
      problem = error.message;
    } finally {
      busy = false;
    }
  }

  function save(event) {
    event.preventDefault();
    const { slug, ...body } = draft;
    send(slug ? "PUT" : "POST", body);
  }

  function remove() {
    if (confirm(`Delete “${draft.title}”? You can't undo this.`)) send("DELETE");
  }
</script>

<dialog bind:this={dialog} aria-labelledby="editor-title">
  <form onsubmit={save}>
    <h2 id="editor-title">{draft.slug ? "Edit your scenario" : "Write your own scenario"}</h2>
    <label class="field">
      Title
      <input name="title" bind:value={draft.title} required maxlength="100" autocomplete="off" />
    </label>
    <label class="field">
      How hard the caller is to calm
      <select name="difficulty" bind:value={draft.difficulty}>
        <option value="easy">Easy</option>
        <option value="medium">Medium</option>
        <option value="hard">Hard</option>
      </select>
    </label>
    <label class="field">
      What the caller knows
      <textarea
        name="prompt"
        bind:value={draft.prompt}
        required
        maxlength="2567"
        rows="7"
        aria-describedby="prompt-hint"
        placeholder="You are Meena, 34, at home with your father. He slipped in the bathroom and can't get up…"
      ></textarea>
    </label>
    <p class="note" id="prompt-hint">Say who is calling, their first words, where they are, what happened, who is hurt and what changes. Make up every name, number and address.</p>
    <label class="pick">
      <input type="checkbox" name="shared" bind:checked={() => !draft.private, (shared) => (draft.private = !shared)} />
      <span>Share in the marketplace<small>Anyone signed in can play it, and can read what you wrote after they finish.</small></span>
    </label>
    <p class="problem" role="alert">{problem}</p>
    <div class="choices">
      <button class="action" disabled={busy}>Save scenario</button>
      <button type="button" class="quiet" onclick={() => dialog.close()}>Close</button>
      {#if draft.slug}<button type="button" class="quiet danger" onclick={remove} disabled={busy}>Delete</button>{/if}
    </div>
  </form>
</dialog>
