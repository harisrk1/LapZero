"""Engineer radio: template text, every message in two variants.

- **expert**: terse, numbers first, the way a strategist talks.
- **beginner**: plain English for fans, no jargon.

No AI service, no keys, no cost: just templates filled with the engine's
numbers, so every word is traceable to a calculation.
"""

from __future__ import annotations

from .config import COMPOUND_LETTER
from .data import RaceData

TYRE_WORD = {"SOFT": "softs", "MEDIUM": "mediums", "HARD": "hards",
             "INTERMEDIATE": "inters", "WET": "wets"}
TYRE_PLAIN = {"SOFT": "soft tyres", "MEDIUM": "medium tyres", "HARD": "hard tyres",
              "INTERMEDIATE": "intermediate tyres", "WET": "wet tyres"}


def surname(race: RaceData, code: str) -> str:
    d = race.drivers.get(code)
    return d.name.split()[-1] if d and d.name and d.name != code else code


def _sign(x: float) -> str:
    return f"{x:+.1f}".replace("-", "−")


def call(race: RaceData, c: dict) -> dict:
    """Radio text for a live call from ``strategy.live_call``."""
    action = c.get("action", "")
    if action in ("OUT", "NO CALL"):
        msg = "Retired." if action == "OUT" else "No call: wet or unknown tyres."
        plain = "This car is out of the race." if action == "OUT" else \
            "We can't model these conditions, so no call."
        return {"expert": msg, "beginner": plain}

    nxt = c.get("next_compound") or "HARD"
    d = c.get("deltas", {})
    uc = (c.get("undercut") or {})
    ahead, behind = uc.get("ahead"), uc.get("behind")
    best = c.get("best_plan") or {}
    status = c.get("status", "GREEN")
    close = c.get("confidence") == "low"

    if action == "BOX":
        stay = min((v for k, v in d.items() if k != "box_now"), default=0.0)
        e = [f"Box this lap. {TYRE_WORD[nxt].capitalize()}."]
        b = [f"Pit now for {TYRE_PLAIN[nxt]}."]
        if status in ("SC", "VSC"):
            e.insert(0, f"{status}. Pit loss {c.get('pit_loss', 0):.1f}.")
            b.insert(0, f"The {'safety car' if status == 'SC' else 'virtual safety car'} is out, "
                        "so a stop costs about half the usual time.")
        if ahead and ahead.get("on"):
            e.append(f"Undercut on {ahead['driver']} worth {ahead['gain']:.1f}, gap {ahead['gap']:.1f}.")
            b.append(f"Fresh tyres should let us jump {surname(race, ahead['driver'])}, "
                     f"who's just {ahead['gap']:.1f}s ahead.")
        elif behind and behind.get("threat"):
            e.append(f"Covering {behind['driver']}, threat {behind['gain']:.1f} vs gap {behind['gap']:.1f}.")
            b.append(f"{surname(race, behind['driver'])} is close behind and could jump us "
                     "by stopping first, so we go now.")
        e.append(f"Δ vs stay out {_sign(-stay)}s.")
    elif action.startswith("BOX IN"):
        k = c.get("box_in", 0)
        target = c["lap"] + 1 + k
        e = [f"Box in {k}. Target L{target}, {TYRE_WORD[nxt]}. Δ box now {_sign(d.get('box_now', 0))}s."]
        b = [f"Not yet: we'll pit in about {k} lap{'s' if k != 1 else ''} for {TYRE_PLAIN[nxt]}."]
    else:
        stops = best.get("stops") or []
        if stops:
            w = (best.get("windows") or [{}])[0]
            win = f" (window L{w.get('open')}–{w.get('close')})" if w else ""
            e = [f"Stay out. Plan {best.get('label')}, box L{stops[0]}{win}."]
            b = [f"Stay out for now. The tyres are still working; the best time to stop is "
                 f"around lap {stops[0]}."]
        else:
            e = ["Stay out. No more stops, tyres make the flag."]
            b = ["Stay out. These tyres can last to the finish, so no more stops."]
        if "box_now" in d:
            e.append(f"Δ box now {_sign(d['box_now'])}s.")
        if behind and behind.get("threat"):
            e.append(f"Watch {behind['driver']}: undercut threat {behind['gain']:.1f} vs gap {behind['gap']:.1f}.")
            b.append(f"Keep an eye on {surname(race, behind['driver'])} behind: if they stop first "
                     "they might get past.")
    if close:
        e.append("Marginal call.")
        b.append("It's close either way.")
    return {"expert": " ".join(e), "beginner": " ".join(b)}


def plan_label(compounds: list[str]) -> str:
    return "-".join(COMPOUND_LETTER.get(c, "?") for c in compounds)
