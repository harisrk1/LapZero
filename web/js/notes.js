// Preview notes (private mode only): a small "Note" button on every page. Each note
// remembers the page and screen width it was written on, so a change can be found later.

import { get, post } from "./api.js";

export function mountNotes() {
  if (document.getElementById("lz-note")) return;
  const wrap = document.createElement("div");
  wrap.id = "lz-note";
  wrap.innerHTML = `
    <button class="note-fab" type="button" aria-expanded="false" aria-controls="lz-note-panel">Note</button>
    <form class="note-panel" id="lz-note-panel" hidden>
      <label for="lz-note-text" class="label">What should change on this page?</label>
      <textarea id="lz-note-text" rows="4" maxlength="2000" placeholder="e.g. The BOX call is too small on my phone"></textarea>
      <div class="note-row"><a href="#/notes">All notes</a><span id="lz-note-msg" aria-live="polite"></span>
        <button class="btn primary" type="submit">Save note</button></div>
    </form>`;
  document.body.appendChild(wrap);
  const fab = wrap.querySelector(".note-fab"), panel = wrap.querySelector("form"), text = wrap.querySelector("textarea");
  const msg = wrap.querySelector("#lz-note-msg");
  const toggle = (open) => {
    panel.hidden = !open;
    fab.setAttribute("aria-expanded", String(open));
    if (open) { msg.textContent = ""; text.focus(); } else fab.focus();
  };
  fab.addEventListener("click", () => toggle(panel.hidden));
  panel.addEventListener("keydown", (e) => { if (e.key === "Escape") toggle(false); });
  window.addEventListener("hashchange", () => { panel.hidden = true; fab.setAttribute("aria-expanded", "false"); });
  panel.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await post("/api/notes", { page: location.hash || "#/", viewport: `${innerWidth}×${innerHeight}`, text: text.value });
      text.value = "";
      msg.textContent = "Saved.";
      setTimeout(() => { if (msg.textContent === "Saved.") toggle(false); }, 900);
    } catch (err) { msg.textContent = err.message; }
  });
}

export async function loadNotes() { return (await get("/api/notes", {}, { fresh: true })).notes; }
