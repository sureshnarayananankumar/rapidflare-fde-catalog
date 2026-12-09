// NVIDIA Marketplace Product Assistant - browser side.
// Talks only to this app's API: /api/products, /api/chat, /api/demo, /api/feedback.
'use strict';
{
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = async (path, opts) => {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(body.detail || r.statusText); e.status = r.status; throw e; }
  return body;
};

let live = false, demo = [], busy = false;
const history = [];

// ---------- status + demo questions
api('/api/health').then(h => {
  live = h.llm_configured;
  $('status').textContent = live ? 'Live' : 'Recorded answers';
  if (live && h.provider) $('status').title = `Answers by ${h.provider} (${h.model})`;
  $('status').className = 'status' + (live ? ' live' : '');
  if (!live) $('note').textContent = 'This server has no AI key configured, so the suggested questions show answers recorded from the live assistant on 9 Dec 2026.';
}).catch(() => { $('status').textContent = 'Offline'; });

api('/api/demo').then(d => {
  demo = d;
  $('try').innerHTML = d.map((x, i) => `<button data-i="${i}"><span class="k">${esc(x.type)}</span><span class="q">${esc(x.question)}</span></button>`).join('');
}).catch(() => {});
$('try').addEventListener('click', e => { const b = e.target.closest('button'); if (b) ask(demo[+b.dataset.i].question, demo[+b.dataset.i]); });

// ---------- product list
const ORDER = {'System-on-Module':0,'Developer Kit':1,'Board Kit':2,'Edge AI System':3};
const LABEL = {manufacturer:'Manufacturer',product_type:'Type',module_family:'Module family',compute_module:'Module',lifecycle_status:'Lifecycle',ai_tops:'AI performance',ai_tops_super:'AI perf., Super mode',ai_tops_basis:'TOPS basis',fp4_tflops:'FP4',fp32_tflops:'FP32',memory_gb:'Memory',memory_type:'Memory type',memory_bw_gbps:'Memory bandwidth',power_w_min:'Power, min',power_w_max:'Power, max',power_input_v_min:'Input voltage, min',power_input_v_max:'Input voltage, max',op_temp_min_c:'Operating temp., min',op_temp_max_c:'Operating temp., max',module_ttp_max_c:'TTP limit',module_tj_max_c:'Junction limit',cooling:'Cooling',ethernet_ports:'Ethernet ports',poe_ports:'PoE ports',usb_ports:'USB ports',gmsl_camera_inputs:'GMSL cameras',mipi_camera_inputs:'MIPI cameras',has_can:'CAN',cellular:'Cellular',ip_rating:'IP rating',certifications:'Certifications',form_factor:'Form factor',price_usd:'Price'};
let tFilter = '', timer = null;
async function renderList(){
  const params = new URLSearchParams();
  if (tFilter) params.set('type', tFilter);
  const q = $('flt').value.trim(); if (q) params.set('q', q);
  const items = await api('/api/products?' + params).catch(() => []);
  items.sort((a, b) => (ORDER[a.product_type] ?? 9) - (ORDER[b.product_type] ?? 9) || (b.ai_tops_peak || 0) - (a.ai_tops_peak || 0));
  $('list').innerHTML = items.map(p => {
    const life = p.lifecycle_status === 'EOL' ? '<span class="eol">EOL</span>' : '';
    const perf = p.ai_tops_peak ? p.ai_tops_peak + ' TOPS' : p.fp4_tflops ? p.fp4_tflops + ' FP4 TFLOPS' : '';
    const sub = [p.manufacturer, p.memory_gb ? p.memory_gb + ' GB' : '', perf].filter(Boolean).join(' · ');
    return `<button class="row" data-id="${esc(p.id)}" aria-expanded="false"><span class="n">${esc(p.product_name)}${life}</span><span class="s">${esc(sub)}</span></button>`;
  }).join('');
  $('count').textContent = `${items.length} products`;
}
$('list').addEventListener('click', async e => {
  const b = e.target.closest('.row'); if (!b) return;
  const t = b.querySelector('table');
  b.setAttribute('aria-expanded', String(!t));
  if (t) { t.remove(); return; }
  const p = await api('/api/products/' + encodeURIComponent(b.dataset.id)).catch(() => null);
  if (!p) return;
  const rows = Object.keys(LABEL).filter(k => p.specs[k]).map(k => {
    const s = p.specs[k]; const v = s.value === true ? 'Yes' : s.value === false ? 'No' : s.value;
    return `<tr><td>${esc(LABEL[k])}</td><td>${esc(v)}${s.unit ? ' ' + esc(s.unit) : ''}<span class="pg">${s.page ? 'p.' + esc(s.page) : 'derived'}</span></td></tr>`;
  }).join('');
  b.insertAdjacentHTML('beforeend', `<table class="spec">${rows}<tr><td>Datasheet</td><td>${esc(p.datasheet)}</td></tr></table>`);
});
document.querySelector('.seg').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  tFilter = {m:'module', k:'kit', s:'system'}[b.dataset.t] || '';
  document.querySelectorAll('.seg button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  renderList();
});
$('flt').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(renderList, 200); });
renderList();

// ---------- answer formatting (text is escaped first; never trusted as markup)
function md(src){
  const lines = esc(src).split('\n'); let out = '', i = 0;
  const inline = s => s.replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/(^|[\s(])\*([^*\n]+?)\*(?=[\s).,;:]|$)/g,'$1<i>$2</i>').replace(/`([^`]+)`/g,'<code>$1</code>')
    .replace(/\(([^()]*?(?:datasheet|p\.\s?\d)[^()]*)\)/g,'<span class="cite">($1)</span>');
  while (i < lines.length) {
    const l = lines[i];
    const sep = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/;
    if (/^\s*\|/.test(l) || (l.includes('|') && sep.test(lines[i + 1] || ''))) {  // tables with or without a leading pipe
      const rows = []; while (i < lines.length && lines[i].includes('|')) rows.push(lines[i++]);
      const cells = r => r.trim().replace(/^\||\|$/g,'').split('|').map(c => inline(c.trim()));
      const body = rows.filter(r => !sep.test(r) && !/^\s*\|[\s:|-]+\|?\s*$/.test(r));
      out += '<table><tr>' + cells(body[0]).map(c => `<th>${c}</th>`).join('') + '</tr>' + body.slice(1).map(r => '<tr>' + cells(r).map(c => `<td>${c}</td>`).join('') + '</tr>').join('') + '</table>';
      continue;
    }
    if (/^\s*[-*] /.test(l)) { let li = ''; while (i < lines.length && /^\s*[-*] /.test(lines[i])) li += `<li>${inline(lines[i++].replace(/^\s*[-*] /,''))}</li>`; out += `<ul>${li}</ul>`; continue; }
    if (/^#{1,4} /.test(l)) { out += `<p><b>${inline(l.replace(/^#+ /,''))}</b></p>`; i++; continue; }
    if (l.trim()) out += `<p>${inline(l)}</p>`;
    i++;
  }
  return out;
}

// ---------- conversation
$('f').addEventListener('submit', e => { e.preventDefault(); const q = $('q').value.trim(); if (q) ask(q); });
$('q').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('f').requestSubmit(); } });

function add(cls, build){ const d = document.createElement('div'); d.className = cls; build(d); $('log').appendChild(d); $('thread').scrollTop = $('thread').scrollHeight; return d; }

const NICE = {lifecycle_status:'Lifecycle', cooling:'Cooling', op_temp_min_c:'Min. operating temp.', op_temp_max_c:'Max. operating temp.', has_can:'CAN bus', cellular:'Cellular', memory_gb:'Memory', ai_tops:'AI performance', ai_tops_peak:'AI performance', power_w_max:'Max power', gmsl_camera_inputs:'GMSL cameras', mipi_camera_inputs:'MIPI cameras', poe_ports:'PoE ports', ethernet_ports:'Ethernet ports'};
function extras(bot, res, q){
  if (res.close_alternatives && res.close_alternatives.length) {
    const rows = res.close_alternatives.map(a => {
      const v = a.actual === true ? 'Yes' : a.actual === false ? 'No' : a.actual;
      return `<li><b>${esc(a.name)}</b>: meets everything except ${esc(NICE[a.requirement] || a.requirement)} (${esc(v)}${a.page ? ', p.' + esc(a.page) : ''})</li>`;
    }).join('');
    bot.insertAdjacentHTML('beforeend', `<div class="alts"><div class="alts-h">Close alternatives (fail exactly one requirement, checked in code)</div><ul>${rows}</ul></div>`);
  }
  if (res.sources && res.sources.length) {
    const byFile = {};
    res.sources.forEach(s => { (byFile[s.datasheet] = byFile[s.datasheet] || new Set()).add(s.page); });
    const items = Object.entries(byFile).map(([f, ps]) => `<li>${esc(f)}, p.${[...ps].sort().join(', p.')}</li>`).join('');
    bot.insertAdjacentHTML('beforeend', `<details class="more"><summary>Sources (${Object.keys(byFile).length} datasheet${Object.keys(byFile).length === 1 ? '' : 's'})</summary><ul>${items}</ul></details>`);
  }
  if (res.tool_calls && res.tool_calls.length) {
    const items = res.tool_calls.map(t => `<li><code>${esc(t.tool)}(${esc(JSON.stringify(t.input))})</code></li>`).join('');
    bot.insertAdjacentHTML('beforeend', `<details class="more"><summary>How I found this (${res.tool_calls.length} lookup${res.tool_calls.length === 1 ? '' : 's'})</summary><ul>${items}</ul></details>`);
  }
  const bar = document.createElement('div'); bar.className = 'acts';
  bar.innerHTML = '<span>Was this helpful?</span><button data-v="yes" aria-pressed="false">Yes</button><button data-v="no" aria-pressed="false">No</button><span class="sp"></span><button data-c="1">Copy</button>';
  bar.addEventListener('click', async e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.c) { try { await navigator.clipboard.writeText(res.answer); b.textContent = 'Copied'; } catch { b.textContent = 'Copy failed'; } setTimeout(() => { b.textContent = 'Copy'; }, 1500); return; }
    bar.querySelectorAll('[data-v]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    api('/api/feedback', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({question:q, answer:res.answer, helpful:b.dataset.v})}).catch(() => {});
  });
  bot.appendChild(bar);
}

// Read a Server-Sent Events stream from a POST response; call onEvent(name, data) for each event.
async function readSSE(resp, onEvent){
  const reader = resp.body.getReader(); const dec = new TextDecoder(); let buf = '';
  for (;;) {
    const {value, done} = await reader.read(); if (done) break;
    buf += dec.decode(value, {stream: true});
    let i;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, i); buf = buf.slice(i + 2);
      let name = 'message', data = '';
      block.split('\n').forEach(l => { if (l.startsWith('event: ')) name = l.slice(7); else if (l.startsWith('data: ')) data += l.slice(6); });
      if (data) onEvent(name, JSON.parse(data));
    }
  }
}

// Live progress line under "Product Assistant": elapsed time + what the agent is doing (+ countdown when waiting).
function progress(body){
  const t0 = performance.now(); let label = 'Reading your question', waitUntil = 0;
  body.innerHTML = '<div class="prog"><span class="clock">0.0s</span><span class="lbl"></span></div><div class="steps"></div>';
  const clock = body.querySelector('.clock'), lbl = body.querySelector('.lbl'), steps = body.querySelector('.steps');
  const tick = () => {
    clock.textContent = ((performance.now() - t0) / 1000).toFixed(1) + 's';
    const left = Math.ceil((waitUntil - performance.now()) / 1000);
    lbl.textContent = left > 0 ? `${label} · ${left}s` : label + '…';
  };
  const timer = setInterval(tick, 100); tick();
  return {
    step(st){
      if (st.type === 'tool') { const li = document.createElement('div'); li.textContent = '✓ ' + st.label; steps.appendChild(li); }
      label = st.label; waitUntil = st.type === 'waiting' ? performance.now() + st.seconds * 1000 : 0; tick();
    },
    stop(){ clearInterval(timer); return (performance.now() - t0) / 1000; },
  };
}

async function ask(q, demoItem){
  if (busy) return;
  busy = true; $('go').disabled = true; $('q').value = '';
  $('intro')?.remove();
  const when = new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
  add('you', d => { const t = document.createElement('div'); t.className = 't'; t.textContent = q; const m = document.createElement('div'); m.className = 'meta'; m.textContent = 'You · ' + when; d.append(t, m); });
  const bot = add('bot', d => { d.innerHTML = '<div class="who"><span class="av" aria-hidden="true">PA</span>Product Assistant<span class="took"></span></div><div class="body"></div>'; });
  const body = bot.querySelector('.body'), took = bot.querySelector('.took');
  const prog = progress(body);
  try {
    let res;
    if (live) {
      history.push({role:'user', content:q});
      try {
        const resp = await fetch('/api/chat/stream', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({messages: history.slice(-12)})});
        if (!resp.ok) { const b = await resp.json().catch(() => ({})); throw Object.assign(new Error(b.detail || resp.statusText), {status: resp.status}); }
        let err = null;
        await readSSE(resp, (name, data) => {
          if (name === 'step') prog.step(data);
          else if (name === 'answer') res = data;
          else if (name === 'error') err = Object.assign(new Error(data.detail), {status: data.status});
          $('thread').scrollTop = $('thread').scrollHeight;
        });
        if (err) throw err;
        if (!res) throw new Error('The connection closed before the answer arrived. Please ask again.');
        history.push({role:'assistant', content:res.answer});
      } catch (e) { history.pop(); throw e; }
    } else if (demoItem) {
      res = {answer: demoItem.recorded_answer, sources: [], tool_calls: []};
      body.insertAdjacentHTML('beforebegin', '<div class="rec">Recorded answer from the live assistant (9 Dec 2026). Add an AI key on the server for live answers.</div>');
    } else {
      throw Object.assign(new Error('The live assistant is not configured on this server. Try one of the suggested questions to see recorded answers.'), {status: 503});
    }
    const secs = prog.stop();
    took.textContent = live ? ` · answered in ${(res.seconds ?? secs).toFixed(1)}s` : '';
    body.innerHTML = md(res.answer);
    extras(bot, res, q);
  } catch (err) {
    const secs = prog.stop();
    body.textContent = (err.message || 'Something went wrong. Try again.') + ` (after ${secs.toFixed(1)}s)`;
  } finally { busy = false; $('go').disabled = false; $('q').focus(); $('thread').scrollTop = $('thread').scrollHeight; }
}
}
