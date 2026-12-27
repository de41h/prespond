const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export async function api(path, method = "GET") {
  const reply = await fetch(`/api${path}`, { method }).catch(() => null);
  if (reply?.ok) return reply.status === 204 ? null : reply.json();
  const { detail } = (await reply?.json().catch(() => null)) ?? {};
  const message = typeof detail === "string" ? detail : "Prespond can't be reached right now. Try again in a moment.";
  throw Object.assign(new Error(message), { status: reply?.status });
}

// The backend answers 503 while the transcript is saving or another grading is running.
export async function grade(id, pause = 2000, tries = 60) {
  for (;;) {
    try {
      return await api(`/attempts/${id}/grade`, "POST");
    } catch (error) {
      if (error.status !== 503 || !--tries) throw error;
      await wait(pause);
    }
  }
}
