// Fetch wrapper: JSON in, JSON out, friendly errors, small cache.

const cache = new Map();

export class ApiError extends Error {
  constructor(message, status = 0, code = null) { super(message); this.status = status; this.code = code; }
}

async function handle(res) {
  let body = null;
  try { body = await res.json(); } catch { /* not JSON */ }
  if (!res.ok) throw new ApiError(body?.error || `Something went wrong (${res.status}). Please try again.`, res.status, body?.code || null);
  return body;
}

/** Forget cached answers that depend on who is signed in (after sign-in, upgrade, sign-out). */
export function clearCache() { cache.clear(); }

export async function get(path, params = {}, { fresh = false } = {}) {
  const url = path + (Object.keys(params).length ? "?" + new URLSearchParams(params) : "");
  if (!fresh && cache.has(url)) return cache.get(url);
  const p = fetch(url).then(handle).catch((e) => {
    cache.delete(url);
    if (e instanceof ApiError) throw e;
    throw new ApiError("Can't reach the Lap Zero server. Is it running?");
  });
  cache.set(url, p);
  return p;
}

export async function post(path, body) {
  try {
    return await handle(await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }));
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError("Can't reach the Lap Zero server. Is it running?");
  }
}
