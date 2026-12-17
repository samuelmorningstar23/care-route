"""Runs one question through the app's own careroute.search.search() and insists the live
model answered. Shared by calibrate.py and run_eval.py."""
from __future__ import annotations

import time

from metrics import add_backend_to_path


class NotLive(RuntimeError):
    pass


def get_search():
    add_backend_to_path()
    from careroute.search import search  # the same function the API uses
    return search


def run_live(search, text: str, state: str, top_k: int = 5) -> tuple[dict, float]:
    t0 = time.perf_counter()
    try:
        resp = search(text, state=state, top_k=top_k)
    except Exception as exc:  # Param2Error or anything else: the model did not answer
        raise NotLive(f"search failed: {type(exc).__name__}: {getattr(exc, 'code', '')} {exc}") from exc
    ms = (time.perf_counter() - t0) * 1000
    if not isinstance(resp, dict) or "error" in resp:
        raise NotLive(f"search returned an error: {resp.get('error') if isinstance(resp, dict) else resp}")
    if resp.get("mode") != "live":
        raise NotLive(f"mode was {resp.get('mode')!r}, not 'live'. Recorded answers are never scored.")
    return resp, ms


def ranked(resp: dict) -> list[tuple[str, float]]:
    """Ranked (id, score) list regardless of the cutoff: results if matched, else nearest."""
    items = resp.get("results") or resp.get("nearest") or []
    return [(x["id"], float(x["score"])) for x in items]


def best_score(resp: dict) -> float:
    scores = [float(x["score"]) for x in (resp.get("results") or []) + (resp.get("nearest") or [])]
    if not scores:
        raise NotLive("search returned no scores at all, cannot calibrate")
    return max(scores)


WORKERS = 8
RETRIES = 2  # extra tries after the first, for network errors and slow replies


def run_with_retries(search, text: str, state: str, retries: int = RETRIES, wait: float = 1.0) -> tuple[dict, float, int]:
    """run_live with retries. Returns (response, ms of the successful try, tries used). Raises NotLive at the end."""
    last = None
    for attempt in range(retries + 1):
        try:
            resp, ms = run_live(search, text, state)
            return resp, ms, attempt + 1
        except NotLive as exc:
            last = exc
            if "not 'live'" in str(exc):  # a recorded answer will not turn live on a retry
                break
            if attempt < retries:
                time.sleep(wait * (attempt + 1))
    raise last


def run_many(search, items: list[dict], workers: int = WORKERS, retries: int = RETRIES, on_group_done=None) -> list[dict]:
    """Run every item ({"text", "state", "group"}) through search() in a pool of `workers` threads.

    Returns one outcome per item, in the original order: {"resp", "ms", "tries"} or {"error", "tries"}.
    A question that still fails after the retries gets an error and is never dropped quietly.
    on_group_done(group, [(index, outcome), ...]) is called as soon as every item of a group has finished, so each
    group can be saved on its own and one failure does not lose the rest."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    out: list[dict | None] = [None] * len(items)
    left: dict[str, int] = {}
    for it in items:
        left[it["group"]] = left.get(it["group"], 0) + 1

    def one(i):
        it = items[i]
        try:
            resp, ms, tries = run_with_retries(search, it["text"], it["state"], retries)
            return i, {"resp": resp, "ms": ms, "tries": tries}
        except NotLive as exc:
            return i, {"error": str(exc), "tries": retries + 1}
        except Exception as exc:  # never lose the whole run to one question
            return i, {"error": f"{type(exc).__name__}: {exc}", "tries": 1}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, i) for i in range(len(items))]
        for fut in as_completed(futures):
            i, res = fut.result()
            out[i] = res
            g = items[i]["group"]
            left[g] -= 1
            if left[g] == 0 and on_group_done is not None:
                try:
                    on_group_done(g, [(j, out[j]) for j, it in enumerate(items) if it["group"] == g])
                except Exception as exc:  # saving one group must not stop the others
                    print(f"warning: could not save group {g}: {type(exc).__name__}: {exc}")
    return out  # type: ignore[return-value]
