// All preview notes, newest last, with one button that copies them as a list for Claude.

import { post } from "../api.js";
import { loadNotes } from "../notes.js";
import { esc } from "../glossary.js";
import { errorBox } from "../app.js";

const when = (t) => new Date(t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export function asText(notes) {
  return `Lap Zero preview notes (${notes.length}):\n\n` + notes.map((n, i) =>
    `${i + 1}. Page ${n.page} · screen ${n.viewport}\n   ${n.text.replace(/\n/g, "\n   ")}`).join("\n\n");
}

export async function render(main) {
  let notes;
  try { notes = await loadNotes(); } catch (e) { main.innerHTML = errorBox(e.message); return; }
  const draw = () => {
    main.innerHTML = `
    <section class="home-hero"><h1>Preview notes</h1>
      <p>Everything you've noted while browsing. Copy them and paste into your chat with Claude to get them changed.</p></section>
    <div class="row" style="margin:6px 0 12px">
      <button class="btn primary" id="copy" type="button" ${notes.length ? "" : "disabled"}>Copy all for Claude</button>
      <button class="btn" id="clear" type="button" ${notes.length ? "" : "disabled"}>Clear all</button>
      <span id="msg" class="note" aria-live="polite"></span></div>
    ${notes.length ? `<ol class="notes-list">${notes.map((n) => `<li class="panel">
        <header><a href="${esc(n.page)}" class="num">${esc(n.page)}</a><span class="note">${esc(n.viewport)} · ${when(n.created_at)}</span></header>
        <p>${esc(n.text).replace(/\n/g, "<br>")}</p>
        <button class="btn" type="button" data-del="${n.id}">Delete</button></li>`).join("")}</ol>`
      : '<p class="note">No notes yet. Use the <b>Note</b> button at the bottom right of any page.</p>'}`;
    const msg = main.querySelector("#msg");
    main.querySelector("#copy")?.addEventListener("click", async () => {
      const txt = asText(notes);
      try { await navigator.clipboard.writeText(txt); msg.textContent = `Copied ${notes.length} note${notes.length === 1 ? "" : "s"}.`; }
      catch {   // clipboard blocked: show the text to copy by hand
        main.insertAdjacentHTML("beforeend", `<textarea class="notes-copy" readonly rows="10">${esc(txt)}</textarea>`);
        main.querySelector(".notes-copy").select();
        msg.textContent = "Select-all and copy the text below.";
      }
    });
    main.querySelector("#clear")?.addEventListener("click", async () => {
      if (!confirm("Delete every note?")) return;
      notes = (await post("/api/notes/delete", {})).notes; draw();
    });
    main.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
      notes = (await post("/api/notes/delete", { id: +b.dataset.del })).notes; draw();
    }));
  };
  draw();
}
