<script>
  import { onMount, tick } from "svelte";
  import { flip } from "svelte/animate";
  import { cubicOut } from "svelte/easing";
  import { prefersReducedMotion } from "svelte/motion";
  import { fly } from "svelte/transition";
  import { api, grade } from "./api.js";
  import Attempts from "./Attempts.svelte";
  import Home from "./Home.svelte";
  import { chosen, restoreLanguage, t } from "./i18n.svelte.js";
  import { kept, refresh } from "./kept.svelte.js";
  import { keyName } from "./keys.js";
  import Language from "./Language.svelte";
  import Mark from "./Mark.svelte";
  import Marketplace from "./Marketplace.svelte";
  import Nav from "./Nav.svelte";
  import Pulse from "./Pulse.svelte";
  import Result from "./Result.svelte";
  import { startRinging } from "./ring.js";
  import Sample from "./Sample.svelte";
  import Scenarios from "./Scenarios.svelte";
  import Settings from "./Settings.svelte";
  import Welcome from "./Welcome.svelte";

  const TABS = $derived({ home: "", scenarios: t("Pick a call"), attempts: t("Your attempts"), marketplace: t("Marketplace"), settings: t("Settings") });

  let screen = $state("home");
  let user = $state();
  let scenario = $state("");
  let problem = $state("");
  let busy = $state(false);
  let lines = $state([]);
  let seconds = $state(0);
  let attempt = $state();
  let step = $state(0);
  let talking = $state(false);

  let pulse, line, attemptId, stopRinging, timer;

  const easy = (duration, delay = 0) => (prefersReducedMotion.current ? { duration: 0 } : { duration, delay, easing: cubicOut });
  const clock = $derived(`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`);
  const tabbed = $derived(user && (screen in TABS || screen === "result"));
  const titled = $derived(tabbed && TABS[screen]);
  const turns = $derived(
    lines.reduce((all, { id, who, text }) => {
      if (all.at(-1)?.who === who) all.at(-1).text += ` ${text}`;
      else all.push({ id, who, text });
      return all;
    }, []),
  );

  onMount(() => {
    restoreLanguage();
    start();
    return () => {
      stopRinging?.();
      line?.hangUp();
    };
  });

  $effect(() => {
    document.title = t("Prespond: practise taking the 112 call");
  });

  // Remembering who is signed in lets the next visit show everything while the backend wakes up.
  $effect(() => {
    if (user) localStorage.user = JSON.stringify(user);
    else if (user === null) localStorage.removeItem("user");
  });

  async function start() {
    const remembered = localStorage.user && localStorage.welcomed;
    if (remembered) {
      user = JSON.parse(localStorage.user);
      if (location.hash) route();
    }
    try {
      user = await api("/auth/me");
      if (user.onboarded) localStorage.welcomed = "yes";
      else if (localStorage.welcomed) saveOnboarded();
    } catch (error) {
      if (error.status !== 401) {
        user ??= null;
        problem = error.message;
        return;
      }
      user = null;
    }
    if (!localStorage.welcomed) show("welcome");
    else if (location.hash && !(remembered && user)) route();
  }

  function route() {
    // Going back during a call hangs up, which leads on to the grade.
    if (screen === "call") return line.hangUp();
    quiet();
    problem = "";
    const place = (user && location.hash.slice(1)) || "home";
    if (Object.hasOwn(TABS, place)) show(place);
    else showGrade(place);
  }

  function getStarted() {
    localStorage.welcomed = "yes";
    if (user) saveOnboarded();
    route();
  }

  // If this fails, the browser still remembers and tries again on the next visit.
  function saveOnboarded() {
    api("/auth/onboarded", "POST").catch(() => {});
  }

  function onProblem(error) {
    if (error.status === 401) signedOut();
    problem = error.message;
  }

  function signedOut() {
    user = null;
    history.replaceState(null, "", "/");
    show("home");
  }

  function quiet() {
    stopRinging?.();
    stopRinging = null;
  }

  async function show(next) {
    screen = next;
    await tick();
    scrollTo(0, 0);
    document.querySelector("h1")?.focus({ preventScroll: true });
  }

  async function pickAgain(message = "") {
    quiet();
    history.replaceState(null, "", "#scenarios");
    problem = message;
    await show("scenarios");
  }

  async function ringMe(event) {
    event.preventDefault();
    busy = true;
    problem = "";
    try {
      const query = scenario ? `?scenario=${encodeURIComponent(scenario)}` : "";
      attemptId = (await api(`/attempts${query}`, "POST")).id;
      stopRinging = startRinging(() => pulse?.ring());
      import("./call.js").catch(() => {});
      await show("ringing");
    } catch (error) {
      onProblem(error);
    } finally {
      busy = false;
    }
  }

  async function answer() {
    busy = true;
    problem = "";
    quiet();
    try {
      const { openLine } = await import("./call.js");
      if (screen !== "ringing") return;
      line = openLine({ pushToTalk: user.settings.push_to_talk, onCaller, onYou, onVoice, onEnd });
      const heard = await line.allowMic();
      if (!heard || screen !== "ringing") {
        line.hangUp();
        if (screen === "ringing") problem = t("Prespond can't hear you. Allow the microphone in your browser, then answer again.");
        return;
      }
      lines = [];
      seconds = 0;
      talking = false;
      await show("call");
      await line.connect(attemptId, chosen.language);
      timer = setInterval(() => seconds++, 1000);
    } catch {
      if (screen === "call") onEnd();
      else problem = t("The call didn't connect. Try answering again.");
    } finally {
      busy = false;
    }
  }

  function talk(on) {
    if (on === talking || screen !== "call") return;
    talking = on;
    line.talk(on);
  }

  function onKey(event) {
    if (screen !== "call" || !user.settings.push_to_talk || event.code !== user.settings.talk_key) return;
    event.preventDefault();
    talk(event.type === "keydown");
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
    if (loud > 0.015 && screen === "call") pulse.speak(who, loud);
  }

  function onEnd() {
    if (screen !== "call") return;
    clearInterval(timer);
    if (lines.length) showGrade(attemptId);
    else pickAgain(t("The call dropped before anyone spoke, so it wasn't graded."));
  }

  async function showGrade(id) {
    attemptId = id;
    problem = "";
    history.replaceState(null, "", `#${id}`);
    if (screen !== "grading") await show("grading");
    try {
      const graded = await grade(id);
      if (screen !== "grading" || attemptId !== id) return;
      attempt = graded;
      if (kept.calls) refresh("calls").catch(() => {});
      await show("result");
    } catch (error) {
      if (screen !== "grading" || attemptId !== id) return;
      if (error.status === 401) onProblem(error);
      else if ([404, 409, 410, 422].includes(error.status)) await pickAgain(error.message);
      else problem = error.message;
    }
  }

  async function leave(path, method) {
    await api(path, method).then(signedOut, onProblem);
  }
</script>

{#snippet begin()}
  {#if user}
    <a class="action" href="#scenarios">{t("Take a call")}</a>
  {:else}
    <a class="action" href="/api/auth/google">
      <svg class="google" viewBox="0 0 48 48" aria-hidden="true">
        <path fill="#ea4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
        <path fill="#4285f4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
        <path fill="#fbbc05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
        <path fill="#34a853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
      </svg>
      {t("Sign in with Google")}
    </a>
  {/if}
{/snippet}

{#snippet alert()}
  <p class="problem" role="alert">{t(problem)}</p>
{/snippet}

<svelte:window onhashchange={route} onkeydown={onKey} onkeyup={onKey} onpointerup={() => talk(false)} onpointercancel={() => talk(false)} onblur={() => talk(false)} />

<div class={["page", { tabbed, titled }]} data-screen={screen}>
  <header>
    {#if titled}
      <h1 tabindex="-1">{titled}</h1>
    {:else}
      <span class="wordmark">
        <Mark />
        Prespond
      </span>
    {/if}
    {#if screen === "call"}
      <time class="clock">{clock}</time>
    {:else if screen === "home" && !user}
      <Language small />
    {/if}
  </header>
  {#if tabbed || user === undefined}<Nav {screen} />{/if}

  <main>
    <div class="band" class:tall={["home", "ringing", "grading", "welcome"].includes(screen)}>
      <div class="copy">
        {#if screen === "welcome"}
          <Welcome bind:step ondone={getStarted} />
        {:else if screen === "home"}
          <h1 tabindex="-1">{t("Take the 112 call before it’s real")}</h1>
          {#if user === undefined}
            <span class="action skeleton"></span>
          {:else}
            {@render begin()}
          {/if}
          {#if user === null}<p class="note">{t("Google only confirms it’s you, so your practice calls stay yours. We never see your name or email.")}</p>{/if}
          {@render alert()}
        {:else if screen === "ringing"}
          <h1 tabindex="-1">{t("112 is ringing")}</h1>
          <p class="lead">{t("Your microphone turns on when you answer.")}</p>
          <div class="choices">
            <button type="button" class="action" onclick={answer} disabled={busy}>{t("Answer")}</button>
            <button type="button" class="action plain" onclick={() => pickAgain()} disabled={busy}>{t("Not now")}</button>
          </div>
          {@render alert()}
        {:else if screen === "call"}
          <h1 class="visually-hidden" tabindex="-1">{t("On the call")}</h1>
        {:else if screen === "grading"}
          <h1 tabindex="-1">{t("Going back over your call")}</h1>
          {#if problem}
            <div class="choices">
              <button type="button" class="action" onclick={() => showGrade(attemptId)}>{t("Grade it again")}</button>
              <button type="button" class="action plain" onclick={() => pickAgain()}>{t("Take another call")}</button>
            </div>
          {:else}
            <p class="lead">{t("This takes a few seconds.")}</p>
          {/if}
          {@render alert()}
        {:else if screen in TABS}
          {@render alert()}
        {:else}
          <p class="score">{attempt.grade.score}</p>
          <div>
            <h1 tabindex="-1">{t(attempt.scenario.title)}</h1>
            <p class="lead">{t("Out of 100. The better the call, the more of the line is calm.")}</p>
            <a class="action" href="#scenarios">{t("Take another call")}</a>
          </div>
        {/if}
      </div>
      {#if screen === "home"}<Sample />{/if}
      {#if screen === "welcome"}
        <Pulse screen="result" score={[0, 35, 70, 100][step]} />
      {:else if screen === "home" || !(screen in TABS)}
        <Pulse bind:this={pulse} {screen} score={attempt?.grade?.score} />
      {/if}
    </div>

    {#if screen === "home"}
      <Home action={user === undefined ? undefined : begin} />
    {:else if screen === "scenarios"}
      <Scenarios {user} {busy} bind:scenario onring={ringMe} onproblem={onProblem} />
    {:else if screen === "attempts"}
      <Attempts onproblem={onProblem} />
    {:else if screen === "marketplace"}
      <Marketplace {user} onproblem={onProblem} />
    {:else if screen === "settings"}
      <Settings bind:settings={user.settings} onsignout={() => leave("/auth/logout", "POST")} ondelete={() => leave("/auth/me", "DELETE")} onproblem={onProblem} />
    {:else if screen === "call"}
      <div class="talk">
        <div class="lines" role="log" lang={chosen.language}>
          {#each turns.slice(-3) as said (said.id)}
            <p class={["said", said.who]} in:fly={{ y: 16, ...easy(300, 150) }} animate:flip={easy(300)}>
              <span>{said.who === "you" ? t("You") : t("Caller")}</span>
              {said.text}
            </p>
          {:else}
            <p class="caller">{t("Connecting…")}</p>
          {/each}
        </div>
        <div class="choices">
          {#if user.settings.push_to_talk}
            <button type="button" class={["action hold", { plain: !talking }]} aria-pressed={talking} onpointerdown={() => talk(true)} oncontextmenu={(event) => event.preventDefault()}>{t("Hold to talk")}<span class="key">({keyName(user.settings.talk_key)})</span></button>
          {/if}
          <button type="button" class="action ruby" onclick={() => line.hangUp()}>{t("Hang up")}</button>
        </div>
      </div>
    {:else if screen === "result"}
      <Result {attempt} />
    {/if}
  </main>

  {#if screen === "home" || screen === "settings"}
    <footer>
      <nav><a href="/privacy">{t("Privacy")}</a><a href="/terms">{t("Terms")}</a></nav>
    </footer>
  {/if}
</div>
