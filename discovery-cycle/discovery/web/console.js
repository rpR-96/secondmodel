(function () {
  "use strict";
  let S = null;
  const $ = (id) => document.getElementById(id);

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function msg(text, kind) {
    const m = $("msg");
    m.textContent = text || "";
    m.className = "msg" + (kind ? " " + kind : "");
  }

  async function api(path, body) {
    const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { method: "GET" };
    const r = await fetch(path, opt);
    let data = null;
    try { data = await r.json(); } catch (e) { data = null; }
    if (!r.ok) throw new Error((data && data.error) || ("HTTP " + r.status));
    return data;
  }

  function fillSelect(sel, items, keep) {
    const prev = keep !== undefined ? keep : sel.value;
    sel.textContent = "";
    for (const it of items) {
      const o = el("option", null, it.label);
      o.value = it.value;
      sel.appendChild(o);
    }
    if (prev && Array.from(sel.options).some((o) => o.value === prev)) sel.value = prev;
  }

  async function refresh() {
    S = await api("/api/state");
    render();
  }

  function render() {
    fillSelect($("run-theme"), [{ value: "all", label: "All themes" }].concat(S.themes.map((t) => ({ value: t.id, label: t.label }))));
    fillSelect($("p-theme"), [{ value: "all", label: "All themes" }].concat(S.themes.map((t) => ({ value: t.id, label: t.label }))));
    fillSelect($("p-status"), [{ value: "all", label: "All statuses" }].concat(S.statuses.map((t) => ({ value: t.id, label: t.label }))));
    renderTiles();
    renderNext();
    renderOps();
    renderProspects();
  }

  function tileRow(boxId, tiles) {
    const box = $(boxId);
    box.textContent = "";
    for (const t of tiles) {
      const d = el("div", "tile");
      d.appendChild(el("b", null, t.value));
      d.appendChild(el("span", null, t.label));
      box.appendChild(d);
    }
  }

  function renderTiles() {
    tileRow("tiles", S.tiles);
    tileRow("crm-tiles", S.crm_tiles);
    const pr = S.proof || {};
    const bud = S.outreach_budget || {};
    $("crm-proof").textContent = "Customer proof: " + (pr.level_label || "no customer conversations logged yet") +
      " · collected $" + Number(pr.collected || 0).toFixed(2) + " · today's first contacts: " +
      (bud.used_today || 0) + "/" + (bud.daily_limit || 0) + " — " + (bud.note || "");
    const tb = $("stage-rows");
    tb.textContent = "";
    for (const s of S.status_counts) {
      const tr = el("tr");
      tr.appendChild(el("td", null, s.label));
      tr.appendChild(el("td", "num", s.count));
      tb.appendChild(tr);
    }
    $("run-meta").textContent = S.run_meta;
  }

  const TABS = ["run", "pipeline", "next", "opps", "prospects"];
  function showTab(name, focus) {
    if (TABS.indexOf(name) < 0) name = "run";
    for (const t of TABS) {
      const btn = $("tab-" + t);
      const on = t === name;
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
      $("panel-" + t).hidden = !on;
      if (on && focus) btn.focus();
    }
    if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  }

  for (const btn of document.querySelectorAll(".tabbar .tab")) {
    btn.addEventListener("click", () => showTab(btn.dataset.tab, true));
    btn.addEventListener("keydown", (e) => {
      const i = TABS.indexOf(btn.dataset.tab);
      let j = -1;
      if (e.key === "ArrowRight") j = (i + 1) % TABS.length;
      else if (e.key === "ArrowLeft") j = (i - 1 + TABS.length) % TABS.length;
      else if (e.key === "Home") j = 0;
      else if (e.key === "End") j = TABS.length - 1;
      if (j >= 0) { e.preventDefault(); showTab(TABS[j], true); }
    });
  }
  window.addEventListener("hashchange", () => showTab(location.hash.slice(1), false));
  showTab(location.hash.slice(1) || "run", false);

  function renderNext() {
    const ol = $("next");
    ol.textContent = "";
    if (!S.next_actions.length) {
      const li = el("li", "muted", "No next actions yet. Run the cycle to find prospects, then send the drafted messages.");
      ol.appendChild(li);
      return;
    }
    for (const a of S.next_actions) {
      const li = el("li");
      li.appendChild(el("span", "status s-" + a.status, a.status));
      li.appendChild(document.createTextNode(" "));
      const strong = el("strong", null, a.author);
      li.appendChild(strong);
      li.appendChild(document.createTextNode(" — " + a.action + " "));
      const link = el("a", null, "post");
      link.href = a.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      li.appendChild(link);
      ol.appendChild(li);
    }
  }

  function renderOps() {
    const box = $("ops");
    box.textContent = "";
    const table = el("table");
    const thead = el("thead");
    const hr = el("tr");
    for (const h of ["Opportunity", "Verdict", "Score", "Priority", "Fit", "Gap", "Proof", "Pain", "Change", "Prospects", "Package"]) hr.appendChild(el("th", null, h));
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = el("tbody");
    for (const o of S.opportunities) {
      const tr = el("tr");
      const td1 = el("td");
      td1.appendChild(el("strong", null, o.name));
      td1.appendChild(el("br"));
      td1.appendChild(el("span", "muted", o.label));
      tr.appendChild(td1);
      const td2 = el("td");
      td2.appendChild(el("span", "badge " + o.verdict, o.verdict));
      tr.appendChild(td2);
      const dash = (v) => (v === null || v === undefined ? "—" : v);
      for (const v of [o.score, o.priority, dash(o.fit), dash(o.gap), o.proof || "—", o.pain, o.change, o.hot + "/" + o.prospects]) tr.appendChild(el("td", "num", v));
      const td3 = el("td");
      td3.appendChild(detailsButton(o));
      td3.appendChild(document.createTextNode(" "));
      if (o.verdict === "rejected") {
        td3.appendChild(el("span", "muted", "not buildable"));
      } else if (o.built) {
        td3.appendChild(el("span", "muted", "built: " + o.built));
        td3.appendChild(el("br"));
        td3.appendChild(buildButton(o, "Rebuild"));
      } else {
        td3.appendChild(buildButton(o, "Build package"));
      }
      tr.appendChild(td3);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    box.appendChild(table);
  }

  function buildButton(o, label) {
    const b = el("button", "ghost", label);
    b.type = "button";
    b.addEventListener("click", async () => {
      b.disabled = true;
      msg("Building " + o.name + "…");
      try {
        const info = await api("/api/build", { theme: o.theme_id });
        msg("Built " + info.name + " -> " + info.dir + "/ (" + info.files.length + " files, outreach includes " + info.prospects + " prospects)", "ok");
        await refresh();
      } catch (e) {
        msg("Build failed: " + e.message, "bad");
        b.disabled = false;
      }
    });
    return b;
  }

  function detailsButton(o) {
    const b = el("button", "ghost", "Details");
    b.type = "button";
    b.title = "Show the full scores, evidence and plan for " + o.name;
    b.setAttribute("aria-label", "Details for " + o.name);
    b.addEventListener("click", () => openDetails(o));
    return b;
  }

  async function openDetails(o) {
    const dlg = $("opp-detail");
    const body = $("detail-body");
    $("detail-title").textContent = o.name + " — full details and scores";
    body.textContent = "";
    body.appendChild(el("p", "muted", "Loading…"));
    if (!dlg.open) dlg.showModal();
    let d;
    try {
      d = await api("/api/opportunity?theme=" + encodeURIComponent(o.theme_id));
    } catch (e) {
      body.textContent = "";
      body.appendChild(el("p", "msg bad", "Could not load details: " + e.message));
      return;
    }
    body.textContent = "";
    renderDetails(d, body);
  }

  function dSection(body, title) {
    const s = el("section", "d-sec");
    s.appendChild(el("h4", null, title));
    body.appendChild(s);
    return s;
  }

  function dTable(box, head, rows, cls) {
    const t = el("table", cls || null);
    const thead = el("thead");
    const hr = el("tr");
    for (const h of head) hr.appendChild(el("th", null, h));
    thead.appendChild(hr);
    t.appendChild(thead);
    const tb = el("tbody");
    for (const r of rows) {
      const tr = el("tr");
      for (const c of r) tr.appendChild(el("td", null, c === null || c === undefined ? "—" : c));
      tb.appendChild(tr);
    }
    t.appendChild(tb);
    box.appendChild(t);
  }

  function dPara(box, cls, text) {
    if (text) box.appendChild(el("p", cls || null, text));
  }

  function dList(box, tag, items) {
    const l = el(tag);
    for (const x of items) l.appendChild(el("li", null, x));
    box.appendChild(l);
    return l;
  }

  function renderDetails(d, body) {
    const dash = (v) => (v === null || v === undefined ? "—" : v);
    const top = el("div", "d-top");
    top.appendChild(el("span", "badge " + d.verdict, d.verdict));
    top.appendChild(el("strong", null, d.label));
    if (d.form) top.appendChild(el("span", "muted", " · form: " + d.form));
    body.appendChild(top);
    const pr = d.proof || {};
    dPara(body, "muted", "Customer proof: " + (pr.level_label || "none") + " · collected $" + Number(pr.collected || 0).toFixed(2) +
      " · MRR $" + Number(pr.mrr || 0).toFixed(2) + " · pilots " + (pr.pilots || 0) + " · paid " + (pr.paid || 0));

    const sc = dSection(body, "Scores");
    const pp = d.priority_parts || {};
    dPara(sc, "d-formula", "Priority " + d.priority + " = 0.5 × demand score " + dash(pp.validation) + " + 0.3 × founder fit " +
      dash(pp.fit) + " + 0.2 × competitive gap " + dash(pp.gap));
    dTable(sc, ["Score component", "Points", "Max"], (d.components || []).map((c) => [c.label, c.points, c.max])
      .concat([["Demand score (sum)", d.score, 100]]), "d-measure");
    dPara(sc, "muted", "Points are phrase counts in the cited public posts, capped per component. A high score is a lead, not a sale.");

    const ck = dSection(body, "Validation checks");
    const ul = el("ul", "d-checks");
    for (const c of d.checks || []) ul.appendChild(el("li", c.passed ? "yes" : "no", (c.passed ? "✓ " : "✗ ") + c.label));
    ck.appendChild(ul);
    if (d.missing && d.missing.length) dPara(ck, "muted", "Missing: " + d.missing.join(", "));

    const q = d.quality || {};
    const c = d.counts || {};
    const qs = dSection(body, "Evidence quality");
    dTable(qs, ["Measure", "Value"], [
      ["Evidence items", c.evidence], ["Pain signals", c.pain], ["Change signals", c.change],
      ["Fresh (≤ 180 days)", q.fresh], ["Last 90 days", q.fresh_90], ["Older than 180 days", q.stale],
      ["Freshness", q.freshness], ["Distinct pain voices", c.pain_voices], ["Threads", q.threads],
      ["Repetition", q.repetition], ["Buying intent", q.buying],
      ["Strong buying-intent items", q.strong_wtp_items], ["Weak buying-intent items", q.weak_wtp_items],
    ], "d-measure");
    if (q.pain_voices && q.pain_voices.length) dPara(qs, "muted", "Voices: " + q.pain_voices.join(", "));

    const m = d.matched || {};
    const mt = dSection(body, "Matched phrases in the posts");
    const chips = el("p", "d-terms");
    let any = false;
    const addChip = (label, list) => {
      if (list && list.length) { any = true; chips.appendChild(el("span", "chip", label + ": " + list.join(", "))); }
    };
    addChip("Strong buying intent", m.strong_wtp);
    addChip("Weak buying intent", m.weak_wtp);
    addChip("Momentum", m.momentum);
    addChip("Solvability", m.solvability);
    addChip("Gap", m.gap);
    if (m.cost_groups) for (const k of Object.keys(m.cost_groups)) addChip("Cost (" + k + ")", m.cost_groups[k]);
    if (any) mt.appendChild(chips); else dPara(mt, "muted", "No scoring phrases matched.");

    const fs = dSection(body, "Founder fit");
    const f = d.fit;
    if (f && f.parts) {
      dPara(fs, "d-formula", "Fit score " + f.score + " / " + (f.max || 100));
      dTable(fs, ["Fit factor", "Level", "Points", "Max"], Object.keys(f.parts).map((k) => {
        const p = f.parts[k];
        return [k, (p.label || "") + " (" + p.level + "/5)", p.points, p.max];
      }), "d-measure");
      dPara(fs, "muted", f.notes || "");
      if (f.profile) dList(fs, "ul", Object.keys(f.profile).map((k) => k + ": " + f.profile[k]));
    } else {
      dPara(fs, "muted", "Founder fit not scored yet; ranking used the neutral fallback (60).");
    }

    const cs = dSection(body, "Competitors and gap");
    const comp = d.competition;
    if (comp && comp.products) {
      dPara(cs, "d-formula", "Gap score " + dash(comp.gap_score) + " / 100 · saturation: " + (comp.saturation || "—") + " · " +
        (comp.product_count || 0) + " products" + (comp.checked_on ? " · pricing checked " + comp.checked_on : ""));
      dTable(cs, ["Product", "Pricing", "Common complaint", "Mentions"], (comp.products || []).map((p) => [p.name, p.pricing, p.complaint, p.mentions]));
      dPara(cs, null, comp.gap || "");
      if (comp.reviews && comp.reviews.length) {
        cs.appendChild(el("h5", null, "Live comments (" + comp.reviews.length + ")"));
        const rl = el("ul", "d-reviews");
        for (const r of comp.reviews) {
          const li = el("li");
          li.appendChild(el("span", "muted", (r.product ? r.product + " · " : "") + (r.author || "?") + " " + (r.date || "").slice(0, 10) + ": "));
          li.appendChild(document.createTextNode("\u201C" + (r.text || "") + "\u201D "));
          if (r.url) {
            const a = el("a", null, "link");
            a.href = r.url; a.target = "_blank"; a.rel = "noopener noreferrer";
            li.appendChild(a);
          }
          rl.appendChild(li);
        }
        cs.appendChild(rl);
      } else {
        dPara(cs, "muted", "No live comments found (the review lookup is best-effort).");
      }
      dPara(cs, "muted", comp.note || "");
    } else {
      dPara(cs, "muted", "No competitor check yet.");
    }

    const sol = d.solution;
    if (sol) {
      const ss = dSection(body, "Solution idea");
      dPara(ss, "d-formula", sol.name + " — " + sol.form);
      dPara(ss, null, "Customer: " + sol.customer);
      dPara(ss, null, "Value proposition: " + sol.value_prop);
      dPara(ss, null, "Wedge: " + sol.wedge);
      ss.appendChild(el("h5", null, "MVP features"));
      dList(ss, "ul", sol.features || []);
      dTable(ss, ["Tier", "Price", "Includes"], (sol.pricing || []).map((p) => [p.name, p.price, p.includes]));
      dPara(ss, "muted", sol.pricing_note || "");
      dPara(ss, null, "Moat: " + (sol.moat || "—"));
      if (sol.risks && sol.risks.length) {
        ss.appendChild(el("h5", null, "Risks"));
        dList(ss, "ul", sol.risks);
      }
      dPara(ss, "muted", "Why now: " + (sol.why_now || "—"));
      const ex = sol.first_experiment;
      if (ex) {
        ss.appendChild(el("h5", null, "First experiment: " + ex.name));
        dPara(ss, null, ex.hypothesis);
        dList(ss, "ol", ex.steps || []);
        dPara(ss, "muted", "Pass: " + ex.pass);
        dPara(ss, "muted", "Kill: " + ex.kill);
      }
    }

    const es = dSection(body, "Cited posts");
    if (d.evidence && d.evidence.length) {
      const ev = el("ul", "d-ev");
      for (const e of d.evidence) {
        const li = el("li");
        if (e.url) {
          const a = el("a", null, e.title || e.url);
          a.href = e.url; a.target = "_blank"; a.rel = "noopener noreferrer";
          li.appendChild(a);
        } else {
          li.appendChild(el("strong", null, e.title || "post"));
        }
        li.appendChild(el("span", "muted", " · " + (e.author || "?") + " · " + (e.date || "undated").slice(0, 10) + " · " + (e.type || "") + " · " + (e.source || "")));
        li.appendChild(el("p", "card-quote", "\u201C" + (e.quote || "") + "\u201D"));
        ev.appendChild(li);
      }
      es.appendChild(ev);
    } else {
      dPara(es, "muted", "No stored evidence for this theme.");
    }
  }

  function renderProspects() {
    const box = $("prospects");
    box.textContent = "";
    if (!S) return;
    const theme = $("p-theme").value;
    const status = $("p-status").value;
    const all = S.prospects.filter((p) => (theme === "all" || p.theme_id === theme) && (status === "all" || p.status === status));
    const limit = 80;
    if (!all.length) {
      box.appendChild(el("p", "muted", "No prospects match. New prospects appear after a cycle on validated or promising themes."));
      return;
    }
    box.appendChild(el("p", "muted", "Showing " + Math.min(all.length, limit) + " of " + all.length + " prospects" + (S.prospect_total > S.prospects.length ? " (" + S.prospect_total + " in state; highest intent and untouched first)" : "") + "."));
    for (const p of all.slice(0, limit)) box.appendChild(prospectCard(p));
  }

  function prospectCard(p) {
    const card = el("article", "card");
    const head = el("div", "card-head");
    head.appendChild(el("strong", null, p.author));
    head.appendChild(el("span", "chip " + p.tier, p.tier + " " + p.intent + "/100"));
    head.appendChild(el("span", "status s-" + p.status, p.status));
    head.appendChild(el("span", "chip " + (p.reviewed ? "rev-yes" : "rev-no"), p.reviewed ? "reviewed" : "not reviewed"));
    if (p.amount !== null && p.amount !== undefined) head.appendChild(el("span", "chip", "$" + p.amount));
    head.appendChild(el("span", "muted", p.label + (p.date ? " · post " + p.date.slice(0, 10) : "") + " · logged " + (p.updated_at || "").slice(0, 10)));
    const link = el("a", null, "Open post ↗");
    link.href = p.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    head.appendChild(link);
    card.appendChild(head);
    card.appendChild(el("p", "card-quote", "\u201C" + p.quote + "\u201D"));
    card.appendChild(el("p", "card-why", p.title + " — why: " + (p.reasons.length ? p.reasons.join("; ") : "weak signal")));

    const actions = el("div", "card-actions");
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", "Status for " + p.author);
    for (const st of S.statuses) {
      const o = el("option", null, st.label);
      o.value = st.id;
      if (st.id === p.status) o.selected = true;
      sel.appendChild(o);
    }
    const note = document.createElement("input");
    note.type = "text";
    note.maxLength = 500;
    note.placeholder = "what happened? (optional note)";
    note.setAttribute("aria-label", "Note for " + p.author);
    const amount = document.createElement("input");
    amount.type = "number";
    amount.min = "0";
    amount.step = "0.01";
    amount.placeholder = "amount $ (pilot/paid)";
    amount.className = "amount";
    amount.setAttribute("aria-label", "Amount received from " + p.author);
    if (p.amount !== null && p.amount !== undefined) amount.value = p.amount;
    const save = el("button", null, "Save");
    save.type = "button";
    save.addEventListener("click", async () => {
      save.disabled = true;
      try {
        const payload = { id: p.id, status: sel.value, note: note.value };
        if (amount.value.trim() !== "") payload.amount = Number(amount.value);
        const rec = await api("/api/prospect", payload);
        msg(rec.author + " -> " + rec.status, "ok");
        await refresh();
      } catch (e) {
        msg("Status not saved: " + e.message, "bad");
        save.disabled = false;
      }
    });
    actions.appendChild(sel);
    actions.appendChild(note);
    actions.appendChild(amount);
    actions.appendChild(save);
    if (!p.reviewed) {
      const rev = el("button", "ghost", "Mark reviewed");
      rev.type = "button";
      rev.title = "Confirm you read and edited this draft before sending it yourself. Nothing is sent.";
      rev.addEventListener("click", async () => {
        rev.disabled = true;
        try {
          await api("/api/review", { id: p.id });
          msg(p.author + ": draft marked reviewed. Nothing was sent.", "ok");
          await refresh();
        } catch (e) {
          msg("Could not mark reviewed: " + e.message, "bad");
          rev.disabled = false;
        }
      });
      actions.appendChild(rev);
    }
    card.appendChild(actions);

    const d1 = document.createElement("details");
    d1.appendChild(el("summary", null, "Draft first message"));
    d1.appendChild(el("pre", null, p.draft));
    card.appendChild(d1);
    if (p.offer_message) {
      const d2 = document.createElement("details");
      d2.appendChild(el("summary", null, "Message after a reply (paid pilot offer)"));
      d2.appendChild(el("pre", null, p.offer_message));
      card.appendChild(d2);
    }
    const copy = el("button", "ghost", "Copy draft");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(p.draft);
        msg("Draft copied.", "ok");
      } catch (e) {
        msg("Clipboard blocked: open the draft and copy the text manually.", "bad");
      }
    });
    card.appendChild(copy);

    if (p.history && p.history.length) {
      const h = el("p", "card-history", "History: " + p.history.map((x) => (x.ts || "").slice(0, 10) + " " + x.status + (x.amount !== null && x.amount !== undefined ? " $" + x.amount : "") + (x.note ? " (" + x.note + ")" : "")).join(" · "));
      card.appendChild(h);
    }
    return card;
  }

  $("run-btn").addEventListener("click", async () => {
    const btn = $("run-btn");
    const days = Number($("run-days").value);
    if (!Number.isInteger(days) || days < 1 || days > 3650) {
      msg("Days must be a whole number between 1 and 3650.", "bad");
      return;
    }
    const sel = $("run-theme").value;
    const body = { themes: sel === "all" ? [] : [sel], days: days, build: $("run-build").checked };
    btn.disabled = true;
    msg("Running cycle… fetching public sources (up to ~30 s).");
    try {
      const r = await api("/api/run", body);
      const run = r.run;
      msg("Run " + run.id + ": " + run.signals + " signals (+" + run.new_signals + " new), " + run.prospects_new + " new prospects, built " + (run.built || "nothing") + ".", "ok");
      await refresh();
    } catch (e) {
      msg("Run failed: " + e.message, "bad");
    } finally {
      btn.disabled = false;
    }
  });
  $("p-theme").addEventListener("change", renderProspects);
  $("p-status").addEventListener("change", renderProspects);
  $("detail-close").addEventListener("click", () => $("opp-detail").close());
  $("opp-detail").addEventListener("click", (e) => { if (e.target === $("opp-detail")) $("opp-detail").close(); });

  refresh().catch((e) => msg("Could not load state: " + e.message, "bad"));
})();
