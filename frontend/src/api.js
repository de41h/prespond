const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export async function api(path, method = "GET", body) {
  const sent = body && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
  const reply = await fetch(`/api${path}`, { method, ...sent }).catch(() => null);
  if (reply?.ok) return reply.status === 204 ? null : reply.json();
  const { detail } = (await reply?.json().catch(() => null)) ?? {};
  let message = "Prespond can't be reached right now. Try again in a moment.";
  if (typeof detail === "string") message = detail;
  else if (reply?.status === 422) message = "Prespond couldn't accept that. Check it and try again.";
  throw Object.assign(new Error(message), { status: reply?.status });
}

export async function every(path) {
  const items = [];
  for (let page = 1, pages = 1; page <= pages; page++) {
    const reply = await api(`${path}?size=100&page=${page}`);
    pages = reply.pages;
    items.push(...reply.items);
  }
  return items;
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
