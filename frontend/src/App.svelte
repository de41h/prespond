<script>
  import { onMount, tick } from "svelte";
  import { flip } from "svelte/animate";
  import { cubicOut } from "svelte/easing";
  import { prefersReducedMotion } from "svelte/motion";
  import { fly } from "svelte/transition";
  import { api, grade } from "./api.js";
  import { LANGUAGES } from "./languages.js";
  import Mark from "./Mark.svelte";
  import Result from "./Result.svelte";
  import { startRinging } from "./ring.js";
  import { createWater } from "./water.js";

  const LEVELS = { home: 0.31, ringing: 0.44, call: 1.15, grading: 0.5 };

  let screen = $state("home");
  let user = $state();
  let scenarios = $state([]);
  let scenario = $state("");
  let language = $state("en-IN");
  let problem = $state("");
  let busy = $state(false);
  let lines = $state([]);
  let seconds = $state(0);
  let attempt = $state();
  let scroll = $state(0);
  let tall = $state(1);

  let canvas, water, line, attemptId, stopRinging, timer;

  const easy = (duration) => ({ duration: prefersReducedMotion.current ? 0 : duration, easing: cubicOut });
  const clock = $derived(`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`);
  const turns = $derived(
    lines.reduce((all, { id, who, text }) => {
      if (all.at(-1)?.who === who) all.at(-1).text += ` ${text}`;
      else all.push({ id, who, text });
      return all;
    }, []),
  );
  const groups = $derived(["easy", "medium", "hard"].map((level) => [level, scenarios.filter((one) => one.difficulty === level)]));
  const level = $derived(
    screen === "result" ? (attempt.grade.score / 100) * 0.96 * Math.max(0, 1 - scroll / (tall * 0.6)) : LEVELS[screen],
  );

  $effect(() => {
    const target = level;
    if (water) water.level = target;
  });

  onMount(() => {
    water = createWater(canvas);
    water.level = level;
    language = Object.keys(LANGUAGES).find((code) => code.startsWith(navigator.language.slice(0, 2))) ?? language;
    start();
    return () => {
      water.stop();
      stopRinging?.();
      line?.hangUp();
    };
  });

  async function start() {
    try {
      user = await api("/auth/me");
      const page = await api("/scenarios?size=100");
      scenarios = page.items;
      if (location.hash) await showGrade(location.hash.slice(1));
    } catch (error) {
      user ??= null;
      if (error.status !== 401) problem = error.message;
    }
  }

  async function show(next) {
    const change = async () => {
      screen = next;
      await tick();
      scrollTo(0, 0);
      document.querySelector("h1")?.focus({ preventScroll: true });
    };
    if (document.startViewTransition && !prefersReducedMotion.current) await document.startViewTransition(change).updateCallbackDone;
    else await change();
  }

  async function goHome(message = "") {
    stopRinging?.();
    stopRinging = null;
    history.replaceState(null, "", "/");
    problem = message;
    await show("home");
  }

  async function ringMe(event) {
    event.preventDefault();
    busy = true;
    problem = "";
    try {
      const query = scenario ? `?scenario=${encodeURIComponent(scenario)}` : "";
      attemptId = (await api(`/attempts${query}`, "POST")).id;
      stopRinging = startRinging(ripple);
      import("./call.js").catch(() => {});
      await show("ringing");
    } catch (error) {
      if (error.status === 401) user = null;
      problem = error.message;
    } finally {
      busy = false;
    }
  }

  function ripple() {
    const button = document.querySelector("[data-screen=ringing] .action")?.getBoundingClientRect();
    if (button) water.drop((button.x + button.width / 2) / innerWidth, 0.98 - button.bottom / tall, 0.5, 0.06);
  }

  async function answer() {
    busy = true;
    problem = "";
    stopRinging?.();
    stopRinging = null;
    try {
      const { openLine } = await import("./call.js");
      line = openLine({ onCaller, onYou, onVoice, onEnd });
      if (!(await line.allowMic())) {
        problem = "Prespond can't hear you. Allow the microphone in your browser, then answer again.";
        return;
      }
      lines = [];
      seconds = 0;
      await show("call");
      await line.connect(attemptId, language);
      timer = setInterval(() => seconds++, 1000);
    } catch {
      if (screen === "call") onEnd();
      else problem = "The call didn't connect. Try answering again.";
    } finally {
      busy = false;
    }
  }

  function onCaller(id, text) {
    const said = lines.find((one) => one.id === `caller-${id}`);
    if (said) said.text = text;
    else lines.push({ id: `caller-${id}`, who: "caller", text });
  }

  function onYou(text, final) {
    const saying = lines.findLast((one) => one.who === "you" && !one.final);
    if (saying) Object.assign(saying, { text, final });
    else if (text.trim()) lines.push({ id: `you-${lines.length}`, who: "you", text, final });
  }

  function onVoice(who, loud) {
    if (loud < 0.015 || screen !== "call") return;
    const near = () => (Math.random() - 0.5) * 0.3;
    if (who === "caller") water.drop(0.74 + near(), 0.68 + near(), Math.min(loud * 0.9, 0.16), 0.05);
    else water.drop(0.68 + near() * 1.6, 0.2 + near() * 0.6, Math.min(loud * 1.1, 0.18), 0.09, true);
  }

  function onEnd() {
    if (screen !== "call") return;
    clearInterval(timer);
    if (lines.length) showGrade(attemptId);
    else goHome("The call dropped before anyone spoke, so it wasn't graded.");
  }

  async function showGrade(id) {
    attemptId = id;
    problem = "";
    history.replaceState(null, "", `#${id}`);
    if (screen !== "grading") await show("grading");
    try {
      attempt = await grade(id);
      await show("result");
    } catch (error) {
      if ([404, 409, 410, 422].includes(error.status)) await goHome(error.message);
      else problem = error.message;
    }
  }

  async function signOut() {
    await api("/auth/logout", "POST").then(() => (user = null), (error) => (problem = error.message));
  }
</script>

<svelte:window bind:scrollY={scroll} bind:innerHeight={tall} />

{#snippet alert()}
  <p class="problem" role="alert">{problem}</p>
{/snippet}

<canvas bind:this={canvas} aria-hidden="true"></canvas>

<div class="page" data-screen={screen}>
  <header>
    <span class="wordmark">
      <Mark />
      Prespond
    </span>
    {#if screen === "call"}
      <time class="clock">{clock}</time>
    {:else if screen === "home" && user}
      <button type="button" class="quiet" onclick={signOut}>Sign out</button>
    {/if}
  </header>

  <main>
    {#if screen === "home"}
      <h1 tabindex="-1">Take the 112 call before it’s real.</h1>
      <p class="lead">A panicking AI caller rings you, in your own language.</p>
      {#if user}
        <form onsubmit={ringMe}>
          <label>
            Speak
            <select name="language" bind:value={language} style:--script="var(--anek-{LANGUAGES[language][1]})">
              {#each Object.entries(LANGUAGES) as [code, [name]] (code)}
                <option value={code} lang={code}>{name}</option>
              {/each}
            </select>
          </label>
          <label>
            Emergency
            <select name="scenario" bind:value={scenario}>
              <option value="">Surprise me</option>
              {#each groups as [difficulty, calls] (difficulty)}
                {#if calls.length}
                  <optgroup label={difficulty[0].toUpperCase() + difficulty.slice(1)}>
                    {#each calls as call (call.slug)}
                      <option value={call.slug}>{call.title}</option>
                    {/each}
                  </optgroup>
                {/if}
              {/each}
            </select>
          </label>
          <button class="action" disabled={busy}>Ring me</button>
        </form>
      {:else}
        <a class="action late" href="/api/auth/google">Sign in with Google</a>
        <p class="note">Google only confirms it’s you, so your practice calls stay yours. We never see your name or email.</p>
      {/if}
      {@render alert()}
    {:else if screen === "ringing"}
      <h1 tabindex="-1">112 is ringing.</h1>
      <p class="lead">Your microphone turns on when you answer.</p>
      <div class="choices">
        <button type="button" class="action green" onclick={answer} disabled={busy}>Answer</button>
        <button type="button" class="quiet" onclick={() => goHome()} disabled={busy}>Not now</button>
      </div>
      {@render alert()}
    {:else if screen === "call"}
      <h1 class="visually-hidden" tabindex="-1">On the call</h1>
      <div class="lines" role="log" lang={language}>
        {#each turns.slice(-3) as said (said.id)}
          <p class={said.who} in:fly={{ y: 28, ...easy(500) }} animate:flip={easy(500)}>
            <span lang="en">{said.who === "you" ? "You" : "Caller"}</span>
            {said.text}
          </p>
        {:else}
          <p class="caller" lang="en">Connecting…</p>
        {/each}
      </div>
      <button type="button" class="action" onclick={() => line.hangUp()}>Hang up</button>
    {:else if screen === "grading"}
      <h1 tabindex="-1">Going back over your call.</h1>
      {#if problem}
        <div class="choices">
          <button type="button" class="action" onclick={() => showGrade(attemptId)}>Grade it again</button>
          <button type="button" class="quiet" onclick={() => goHome()}>Take another call</button>
        </div>
      {:else}
        <p class="lead">This takes a few seconds.</p>
      {/if}
      {@render alert()}
    {:else}
      <Result {attempt} onagain={() => goHome()} />
    {/if}
  </main>

  <footer>
    <p>This is practice and never connects to 112. In a real emergency, <a href="tel:112">call 112</a>.</p>
    {#if screen === "home"}
      <nav><a href="/privacy">Privacy</a><a href="/terms">Terms</a></nav>
    {/if}
  </footer>
</div>
