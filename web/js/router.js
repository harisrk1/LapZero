// Hash router. The URL hash holds the full view state, so any view can be
// shared: #/whatif/0/1?driver=KAI&change=add:31:M

export const VIEWS = ["home", "replay", "planner", "whatif", "verdicts", "predictions", "accuracy", "model", "about",
  "report", "account", "pro", "legal", "notes"];
// Pages that belong to no race: their URL has no year or round.
export const NO_RACE = new Set(["home", "about", "account", "pro", "legal", "notes"]);

export function parse(hash = location.hash) {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const [view = "home", year, round] = path.split("/").filter(Boolean);
  return {
    view: VIEWS.includes(view) ? view : "home",
    year: year !== undefined && !Number.isNaN(+year) ? +year : null,
    round: round !== undefined && !Number.isNaN(+round) ? +round : null,
    params: Object.fromEntries(new URLSearchParams(query)),
  };
}

export function href(view, year, round, params = {}) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  const path = NO_RACE.has(view) ? `#/${view === "home" ? "" : view}` : `#/${view}/${year}${round != null ? "/" + round : ""}`;
  return path + (q.toString() ? "?" + q : "");
}

/** Update the URL. replace=true doesn't add a history entry (e.g. while scrubbing). */
export function go(view, year, round, params, replace = false) {
  const h = href(view, year, round, params);
  if (replace) history.replaceState(null, "", h);
  else if (location.hash !== h) location.hash = h;
}
