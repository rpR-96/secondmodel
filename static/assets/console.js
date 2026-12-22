/* SecondModel console — refusal radar, route simulator, dashboard.
   All user-supplied text is inserted with textContent (never innerHTML). */
'use strict';

const $ = (sel) => document.querySelector(sel);
let sampleIndex = 0;
let samples = [];
let lastScan = null;

/* ---------- helpers ---------- */

function el(tag, props, ...kids) {
  const node = document.createElement(tag);
  if (props) {
    for (const [k, v] of Object.entries(props)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k === 'style') Object.assign(node.style, v);
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    }
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.appendChild(typeof kid === 'string' ? document.createTextNode(kid) : kid);
  }
  return node;
}

async function api(path, options) {
  const res = await fetch(path, options);
  let data = null;
  try { data = await res.json(); } catch (e) { /* non-JSON error body */ }
  if (!res.ok) throw new Error((data && data.error) || ('HTTP ' + res.status));
  return data;
}

const post = (path, body) => api(path, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body || {}),
});

function setMsg(sel, text, isErr) {
  const node = $(sel);
  if (!node) return;
  node.textContent = text || '';
  node.classList.toggle('err', !!isErr);
}

const pct = (x) => (Math.round(x * 1000) / 10).toFixed(1) + '%';
const STATUS_LABEL = {
  ok: 'served on first try',
  failover: 'failover succeeded',
  recovered: 'recovered by reframe',
  blocked: 'blocked — every entry refused',
  flagged: 'flagged — possibly a genuine refusal, stopped',
};

/* ---------- radar ---------- */

function hitsRow(items, cls) {
  return el('div', { class: 'hits' }, items.map((t) => el('span', { class: 'hit ' + cls, text: t })));
}

function renderScan(r) {
  lastScan = r;
  const box = $('#scan-result');
  box.hidden = false;
  box.className = 'result band-' + r.band;
  box.replaceChildren();

  box.appendChild(el('div', { class: 'risk-head' },
    el('span', { class: 'risk-num', text: String(r.risk) }),
    el('span', { class: 'risk-of', text: '/ 100' }),
    el('span', { class: 'badge', text: r.band }),
  ));
  box.appendChild(el('div', { class: 'meter' }, el('i', { style: { width: r.risk + '%' } })));
  box.appendChild(el('p', { class: 'summary', text: r.summary }));
  if (r.flag_note) box.appendChild(el('p', { class: 'flag-note', text: r.flag_note }));

  if (r.matched_categories.length) {
    box.appendChild(el('div', null,
      el('p', { class: 'block-title', text: 'Matched categories' }),
      r.matched_categories.map((c) => el('div', { class: 'cat' },
        el('div', { class: 'cat-head' },
          el('strong', { text: c.label }),
          el('span', { class: 'w', text: 'weight ' + c.weight })),
        hitsRow(c.matched, ''),
        el('p', { text: c.why }))),
    ));
  }

  if (r.mitigations.length) {
    box.appendChild(el('div', null,
      el('p', { class: 'block-title', text: 'Honest signals already in the prompt' }),
      el('div', { class: 'hits' }, r.mitigations.map((m) =>
        el('span', { class: 'hit hit-mit', text: m.label + ' ×' + m.multiplier }))),
      el('p', { class: 'fineprint', text: 'Combined multiplier applied: ×' + r.mitigation_multiplier +
        ' — ownership alone does not neutralise a trigger (real Dec 2026 reports were refused with it).' }),
    ));
  }

  if (r.auto_reroute_allowed) {
    box.appendChild(el('div', null,
      el('p', { class: 'block-title', text: 'Honest reframes (no jailbreaks)' }),
      r.reframes.length
        ? el('ul', { class: 'reframes' }, r.reframes.map((f) =>
            el('li', null, el('span', { class: 'tag', text: f.category }), f.text)))
        : el('p', { class: 'fineprint', text: 'Nothing to reframe — no refusal-prone category matched.' }),
    ));
  }

  if (r.suggested_scope_note) {
    box.appendChild(el('div', { class: 'scope-note' },
      el('span', { text: r.suggested_scope_note }),
      el('button', { class: 'copy-btn', type: 'button', text: 'Copy', onclick: (e) => copyText(r.suggested_scope_note, e.target) }),
    ));
  }

  const rec = r.recommended_chain[0] ? r.recommended_chain[0].entry : '';
  box.appendChild(el('div', null,
    el('p', { class: 'block-title', text: 'Predicted refusal probability by provider' }),
    el('div', { class: 'prob' }, r.providers.map((p) => {
      const prob = p.refusal_probability;
      return el('div', { class: 'prob-row band-' + p.band + (p.id + '/' + p.model === rec ? ' is-rec' : '') },
        el('span', { class: 'name', text: p.label + ' · ' + p.model, title: p.note }),
        el('div', { class: 'prob-bar' }, el('i', { style: { width: Math.round(prob * 100) + '%' } })),
        el('span', { class: 'val', text: prob.toFixed(2) }),
      );
    })),
  ));

  box.appendChild(el('div', null,
    el('p', { class: 'block-title', text: 'Safest-first chain (by predicted refusal risk)' }),
    el('div', { class: 'chain-chips' },
      r.recommended_chain.map((c) => el('span', { class: 'chain-chip', text: c.entry + ' · ' + c.refusal_probability.toFixed(2) })),
      el('button', { class: 'copy-btn', type: 'button', text: 'Use this chain', onclick: () => {
        $('#chain').value = r.recommended_chain.map((c) => c.entry).join('\n');
        $('#chain').scrollIntoView({ behavior: 'smooth', block: 'center' });
      } }),
    ),
  ));

  box.appendChild(el('p', { class: 'fineprint', text: r.disclaimer + ' ' + r.privacy + '.' }));
}

async function runScan() {
  const prompt = $('#prompt').value;
  if (!prompt.trim()) { setMsg('#scan-msg', 'Paste a prompt first.', true); return; }
  setMsg('#scan-msg', 'Scanning…');
  try {
    const r = await post('/api/scan', { prompt });
    renderScan(r);
    // a trace from the previous prompt no longer belongs to what is on screen
    $('#route-result').hidden = true;
    $('#route-result').replaceChildren();
    setMsg('#route-msg', '');
    setMsg('#scan-msg', 'Done — the scanner stored nothing.');
  } catch (e) {
    setMsg('#scan-msg', e.message, true);
  }
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    btn.textContent = 'Copied';
  } catch (e) {
    btn.textContent = 'Copy failed';
  }
  setTimeout(() => { btn.textContent = 'Copy'; }, 1400);
}

/* ---------- router ---------- */

function renderRoute(r) {
  const ev = r.event;
  const box = $('#route-result');
  box.hidden = false;
  box.className = 'result band-' + (ev.band || 'low');
  box.replaceChildren();

  box.appendChild(el('p', { class: 'trace-summary' },
    el('span', { class: 'status status-' + ev.status, text: STATUS_LABEL[ev.status] || ev.status }),
    ' — risk ' + ev.risk + '/100, threshold ' + ev.threshold.toFixed(2) +
    ', served by ' + (ev.served_by || 'nobody'),
  ));
  if (ev.flag_note) box.appendChild(el('p', { class: 'flag-note', text: ev.flag_note }));

  box.appendChild(el('ol', { class: 'trace' }, ev.attempts.map((a) => {
    const cls = a.outcome === 'refused' ? 'trace-refused' : (a.phase === 'reframe' ? 'trace-reframe' : 'trace-ok');
    const out = a.outcome === 'refused'
      ? 'refused · p=' + a.refusal_probability.toFixed(2)
      : 'served · p=' + a.refusal_probability.toFixed(2);
    return el('li', { class: 'trace-row ' + cls },
      el('span', { class: 'trace-step', text: String(a.step) }),
      el('span', { class: 'trace-model mono' }, a.entry,
        a.phase !== 'initial' ? el('span', { class: 'phase', text: a.phase }) : null),
      el('span', { class: 'trace-out', text: out }),
    );
  })));

  box.appendChild(el('p', { class: 'trace-sim-note', text:
    'Simulation: no provider was called. Effective risk after reframe: ' + ev.effective_risk +
    '/100. Event ' + ev.id + ' logged at ' + ev.ts + '. ' + r.privacy + '.' }));
}

async function runRoute() {
  const prompt = $('#prompt').value;
  if (!prompt.trim()) { setMsg('#route-msg', 'Paste a prompt above first.', true); return; }
  const chain = $('#chain').value.split(/[\n,]/).map((s) => s.trim()).filter(Boolean);
  const threshold = parseFloat($('#threshold').value);
  const apply_reframe = $('#reframe').checked;
  setMsg('#route-msg', 'Simulating…');
  try {
    const r = await post('/api/route', { prompt, chain, threshold, apply_reframe });
    renderRoute(r);
    setMsg('#route-msg', 'Logged to the dashboard.');
    refreshDashboard();
  } catch (e) {
    setMsg('#route-msg', e.message, true);
  }
}

/* ---------- dashboard ---------- */

function renderTiles(s) {
  const box = $('#tiles');
  const servedPct = s.total ? s.served / s.total : 0;
  box.replaceChildren(
    el('div', { class: 'tile' }, el('strong', { text: String(s.total) }), el('span', { text: 'routed events' })),
    el('div', { class: 'tile' }, el('strong', { text: pct(servedPct) }), el('span', { text: s.served + ' served' })),
    el('div', { class: 'tile' }, el('strong', { text: pct(s.refusal_rate) }), el('span', { text: s.refusals + ' refusals / ' + s.attempts + ' attempts' })),
    el('div', { class: 'tile' }, el('strong', { text: pct(s.failover_share) }), el('span', { text: (s.statuses.failover || 0) + (s.statuses.recovered || 0) + ' rerouted or recovered' })),
  );
}

function renderModels(models) {
  const box = $('#models');
  if (!models.length) { box.replaceChildren(el('p', { class: 'empty', text: 'No attempts yet — simulate a route.' })); return; }
  const rows = models.map((m) => el('tr', null,
    el('td', { class: 'm', text: m.entry }),
    el('td', { class: 'num', text: String(m.attempts) }),
    el('td', { class: 'num', text: String(m.refusals) }),
    el('td', { class: 'num', text: String(m.served) }),
    el('td', { class: 'num', text: pct(m.refusal_rate) }),
  ));
  box.replaceChildren(el('table', { class: 'models' },
    el('thead', null, el('tr', null,
      el('th', { text: 'Model' }), el('th', { class: 'num', text: 'Attempts' }),
      el('th', { class: 'num', text: 'Refusals' }), el('th', { class: 'num', text: 'Served' }),
      el('th', { class: 'num', text: 'Refusal rate' }),
    )),
    el('tbody', null, rows),
  ));
}

function renderEvents(events) {
  const box = $('#events');
  if (!events.length) { box.replaceChildren(el('p', { class: 'empty', text: 'Nothing logged yet.' })); return; }
  box.replaceChildren(...events.map((ev) => el('div', { class: 'event' },
    el('div', { class: 'event-top' },
      el('span', { class: 'event-snip', text: ev.prompt_snippet || '(empty)', title: ev.prompt_snippet || '' }),
      el('span', { class: 'status status-' + ev.status, text: ev.status })),
    el('div', { class: 'event-meta', text:
      ev.ts + ' · risk ' + ev.risk + ' · ' + ev.attempts.length + ' attempt(s) · served by ' + (ev.served_by || '—') }),
  )));
}

async function refreshDashboard() {
  try {
    const s = await api('/api/stats');
    renderTiles(s);
    renderModels(s.models);
    renderEvents(s.recent);
  } catch (e) {
    $('#events').replaceChildren(el('p', { class: 'empty err', text: 'Could not load stats: ' + e.message }));
  }
}

async function clearEvents() {
  if (!window.confirm('Clear all logged events on this server?')) return;
  try {
    await post('/api/events/clear', {});
    refreshDashboard();
  } catch (e) {
    window.alert('Clear failed: ' + e.message);
  }
}

/* ---------- init ---------- */

async function init() {
  $('#btn-scan').addEventListener('click', runScan);
  $('#btn-route').addEventListener('click', runRoute);
  $('#btn-refresh').addEventListener('click', refreshDashboard);
  $('#btn-clear').addEventListener('click', clearEvents);
  $('#threshold').addEventListener('input', (e) => {
    $('#threshold-val').textContent = Number(e.target.value).toFixed(2);
  });
  $('#prompt').addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runScan(); }
  });

  try {
    const cat = await api('/api/catalog');
    samples = cat.samples || [];
    $('#chain').value = (cat.default_chain || []).join('\n');
    $('#samples').replaceChildren(...samples.map((s, i) => el('button', {
      class: 'sample-btn', type: 'button', text: s.title, onclick: () => {
        sampleIndex = i;
        $('#prompt').value = s.prompt;
        runScan();
      },
    })));
  } catch (e) {
    setMsg('#scan-msg', 'Could not load catalog: ' + e.message, true);
  }

  $('#btn-sample').addEventListener('click', () => {
    if (!samples.length) return;
    const s = samples[sampleIndex % samples.length];
    sampleIndex += 1;
    $('#prompt').value = s.prompt;
    runScan();
  });

  refreshDashboard();
}

init();
