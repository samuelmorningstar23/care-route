"""Make demo/: the same web pages with saved real results, for a plain web host such as GitHub Pages.

  .venv/bin/python scripts/build_demo.py

Nothing in demo/ calls a model and no key is needed. The example questions show the real responses that
scripts/record_examples.py saved from Param 2, marked in the page as recorded. Any other question says that
search is not connected. Run the app itself (./run.sh) to ask your own questions.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import api, config  # noqa: E402

SHIM = r"""(function () {
  // Demo only: answers the page's own /api requests from saved files. No model, no key.
  var here = new URL(".", document.currentScript.src).href;
  var realFetch = window.fetch.bind(window), files = {};
  function file(name) { return files[name] || (files[name] = realFetch(here + "data/" + name).then(function (r) { return r.json(); })); }
  function json(body, status) { return new Response(JSON.stringify(body), { status: status || 200, headers: { "Content-Type": "application/json" } }); }
  function same(a, b) { var n = function (s) { return String(s || "").replace(/\s+/g, " ").trim().toLowerCase(); }; return n(a) === n(b); }
  function has(list, value) { return !list || !list.length || list.indexOf(value) >= 0; }
  function inDistrict(r, d) { var l = r.districts || ["all"]; return !d || l.indexOf("all") >= 0 || l.indexOf(d) >= 0; }
  function keep(r, q) { return has(q.stops, r.stop) && has(q.record_types, r.record_type) && inDistrict(r, q.district) && (!q.need || (r.needs || []).indexOf(q.need) >= 0 || (r.needs || []).indexOf("any") >= 0); }
  function words(r) { return JSON.stringify([r.id, r.scheme_name, r.service_tags, r.title, r.summary, r.gives, r.who, r.caveat]).toLowerCase(); }
  async function answer(path, params, body) {
    if (path === "/api/meta") return json(await file("meta.json"));
    if (path === "/api/health") return json(await file("health.json"));
    if (path === "/api/feedback") return new Response(null, { status: 204 });
    if (path === "/api/evaluation") { var e = await file("evaluation.json"); return e ? json(e) : json({ error: { code: "not_found", message: "" } }, 404); }
    if (path === "/api/search") {
      var saved = (await file("recorded.json")).examples.find(function (x) { return same(x.text, body.query) && x.state === body.state; });
      if (!saved) return json({ error: { code: "model_unavailable", message: "This demo page shows saved results for the example questions only." } }, 503);
      var out = JSON.parse(JSON.stringify(saved.response));
      out.mode = "recorded"; out.recorded_at = saved.recorded_at;
      out.route.forEach(function (s) { s.records = s.records.filter(function (x) { return keep(x.record, body); }); });
      out.results = out.results.filter(function (x) { return keep(x.record, body); });
      return json(out);
    }
    var all = await file("records.json"), one = path.match(/^\/api\/records\/(.+)$/);
    if (one) {
      var r = all.find(function (x) { return x.id === decodeURIComponent(one[1]); });
      return r ? json({ record: r, related: (r.related_ids || []).map(function (i) { return all.find(function (x) { return x.id === i; }); }).filter(Boolean) }) : json({ error: { code: "not_found", message: "" } }, 404);
    }
    if (path === "/api/records") {
      var s = params.get("state"), d = params.get("district"), n = params.get("need"), p = params.get("stop"), t = params.get("type"), q = (params.get("q") || "").trim().toLowerCase();
      return json(all.filter(function (x) {
        return (!s || ((x.state === "IN" || x.state === s) && (x.excluded_states || []).indexOf(s) < 0)) && inDistrict(x, d) && (!n || (x.needs || []).indexOf(n) >= 0) && (!p || x.stop === p) && (!t || x.record_type === t) && (!q || words(x).indexOf(q) >= 0);
      }));
    }
    return json({ error: { code: "not_found", message: "" } }, 404);
  }
  window.fetch = function (input, init) {
    var u = new URL(typeof input === "string" ? input : input.url, location.origin);
    if (u.pathname.indexOf("/api/") !== 0) return realFetch(input, init);
    return answer(u.pathname, u.searchParams, init && init.body ? JSON.parse(init.body) : {});
  };
  // The page uses plain addresses such as /records. On a project site they live under a folder, so start from "/".
  if (location.pathname !== "/") history.replaceState(null, "", "/" + location.search);
})();
"""


def main() -> int:
    out = ROOT / "demo"
    frontend = ROOT / "src" / "frontend"
    recorded = config.data_dir() / "recorded_examples.json"
    if not recorded.is_file():
        print("No saved examples yet. Run scripts/record_examples.py with the live model first.", file=sys.stderr)
        return 1
    subprocess.run(["npx", "vite", "build", "--base=./", "--outDir", str(out), "--emptyOutDir"], cwd=frontend, check=True, stdout=subprocess.DEVNULL)
    data = out / "data"
    data.mkdir()
    records = json.loads((config.data_dir() / "records.json").read_text(encoding="utf-8"))
    health = api.health()
    health["model_ready"] = False
    results = config.evaluation_results()
    for name, body in {
        "meta.json": api.meta(), "health.json": health, "records.json": records,
        "recorded.json": json.loads(recorded.read_text(encoding="utf-8")),
        "evaluation.json": json.loads(results.read_text(encoding="utf-8")) if results.is_file() else None,
    }.items():
        (data / name).write_text(json.dumps(body, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "demo.js").write_text(SHIM, encoding="utf-8")
    index = (out / "index.html").read_text(encoding="utf-8")
    # After the page's own script tag (its address is already fixed) and before that script runs.
    index = re.sub(r"</head>", '  <script src="./demo.js"></script>\n  </head>', index, count=1)
    index = index.replace('href="/favicon.svg"', 'href="./favicon.svg"')
    (out / "index.html").write_text(index, encoding="utf-8")
    shutil.copy(out / "index.html", out / "404.html")
    (out / ".nojekyll").write_text("")
    key = config.settings().api_key if hasattr(config.settings(), "api_key") else ""
    if key and any(key in f.read_text(encoding="utf-8", errors="ignore") for f in out.rglob("*") if f.is_file()):
        shutil.rmtree(out)
        print("Stopped: the API key was found in the demo files. The folder was removed.", file=sys.stderr)
        return 1
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"Wrote demo/ ({size:.1f} MB, {len(records)} records, {len(json.loads(recorded.read_text(encoding='utf-8'))['examples'])} saved questions).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
