(function () {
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
