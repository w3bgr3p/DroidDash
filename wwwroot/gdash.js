/* ============================================================
   GDash — ADB control dashboard
   Pure vanilla JS. No build step, no framework.
   Everything is here in one file on purpose — easy to read,
   easy to debug. Open the console; all network calls go through
   api()/apiJson() and log their failures.
   ============================================================ */

'use strict';

/* ---------------- tiny helpers ---------------- */
const $  = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => (
  { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]
));

const LS = {
  base:     'gdash.baseUrl',
  jobs:     'gdash.jobs',
};

/* ---------------- state ---------------- */
const state = {
  base:      localStorage.getItem(LS.base) || 'http://localhost:8000',
  route:     'devices',
  scripts:   null,          // array[string] | null (not loaded)
  devices:   null,          // array | null
  schedules: null,          // array | null
  selected:  new Set(),     // serials selected in devices view
  jobs:      loadJobs(),    // array of job meta (persisted)
  conn:      'idle',        // idle | wait | ok | err
  autoRefresh: localStorage.getItem('gdash.autoRefresh') !== 'false', // auto-refresh jobs page
};

const streams = {};         // job_id -> EventSource
const jobLogs = {};         // job_id -> [{text, cls}]

function loadJobs() {
  try { return JSON.parse(localStorage.getItem(LS.jobs) || '[]'); }
  catch { return []; }
}
function saveJobs() {
  // keep only the 40 most recent so localStorage never bloats
  state.jobs = state.jobs.slice(0, 40);
  localStorage.setItem(LS.jobs, JSON.stringify(
    state.jobs.map(j => ({ job_id: j.job_id, script: j.script, devices: j.devices, created: j.created, status: j.status, exitCode: j.exitCode }))
  ));
}

/* ---------------- API layer ---------------- */
function baseUrl() { return state.base.replace(/\/+$/, ''); }

class ApiError extends Error {
  constructor(status, detail, path) { super(detail); this.status = status; this.detail = detail; this.path = path; }
}

async function api(path, opts = {}) {
  const url = baseUrl() + path;
  let res;
  try {
    res = await fetch(url, opts);
  } catch (e) {
    // network-level failure: server down, DNS, or CORS block.
    // warn (not error) — being offline is an expected, handled state.
    console.warn('[gdash] fetch failed', url, e);
    throw new ApiError(0, 'нет связи с сервером (offline / CORS / неверный адрес)', path);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { const j = await res.json(); if (j && j.detail) detail = j.detail; } catch {}
    throw new ApiError(res.status, detail, path);
  }
  return res;
}
async function apiJson(path, opts) { return (await api(path, opts)).json(); }
const jsonPost = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

/* ---------------- toast ---------------- */
function toast(msg, type = 'info') {
  const icon = type === 'ok' ? 'i-check' : type === 'err' ? 'i-alert' : 'i-link';
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  t.innerHTML = `<svg class="ic"><use href="#${icon}"/></svg><span class="msg">${esc(msg)}</span>`;
  $('#toasts').appendChild(t);
  setTimeout(() => { t.style.opacity = '0'; t.style.transform = 'translateY(8px)'; t.style.transition = 'all .25s'; }, 3600);
  setTimeout(() => t.remove(), 3900);
}

/* ---------------- connection check ---------------- */
function setConn(status, label) {
  state.conn = status;
  const dot = $('#conn-dot'), st = $('#conn-status'), host = $('#conn-host');
  dot.className = 'conn-dot' + (status === 'ok' ? ' ok' : status === 'err' ? ' err' : status === 'wait' ? ' wait' : '');
  st.textContent = label || (status === 'ok' ? 'на связи' : status === 'err' ? 'нет связи' : status === 'wait' ? 'проверка…' : 'не проверено');
  host.textContent = baseUrl().replace(/^https?:\/\//, '');
}

async function checkConn() {
  setConn('wait');
  try {
    state.scripts = await apiJson('/scripts');   // light call, doubles as scripts loader
    setConn('ok');
    return true;
  } catch (e) {
    state.scripts = null;
    setConn('err');
    return false;
  }
}

/* ---------------- router ---------------- */
const VIEWS = {
  devices:   { title: 'устройства',  render: renderDevices  },
  jobs:      { title: 'задачи',      render: renderJobs     },
  schedules: { title: 'расписания',  render: renderSchedules},
  settings:  { title: 'настройки',   render: renderSettings },
};

function go(route) {
  if (!VIEWS[route]) route = 'devices';
  state.route = route;
  location.hash = route;
  $$('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.route === route));
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + route));
  $('#crumb-view').textContent = VIEWS[route].title;
  VIEWS[route].render();
}

/* ============================================================
   VIEW: DEVICES
   ============================================================ */
async function renderDevices() {
  const root = $('#view-devices');
  const sel = state.selected;

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Устройства <span class="ct" id="dev-ct"></span></h1>
        <div class="page-sub">ADB-устройства с диагностикой. Выберите онлайн-устройства и запустите на них скрипт.</div>
      </div>
      <div class="head-spacer"></div>
      <div class="head-actions">
        <button class="btn" id="dev-refresh"><svg class="ic"><use href="#i-refresh"/></svg> Обновить</button>
      </div>
    </div>
    <div id="dev-kpis"></div>
    <div id="dev-selbar"></div>
    <div id="dev-body"></div>
  `;
  $('#dev-refresh').onclick = () => loadDevices(true);

  if (state.devices === null) { loadDevices(); $('#dev-body').innerHTML = loadingBox('Опрашиваю adb…'); }
  else paintDevices();
}

async function loadDevices(announce) {
  $('#dev-body') && ($('#dev-body').innerHTML = loadingBox('Опрашиваю adb…'));
  try {
    state.devices = await apiJson('/devices');
    setConn('ok');
    if (announce) toast(`Найдено устройств: ${state.devices.length}`, 'ok');
    if (state.route === 'devices') paintDevices();
    updateNavCounts();
  } catch (e) {
    state.devices = null;
    setConn('err');
    if (state.route === 'devices') $('#dev-body').innerHTML = errorBox(e);
    updateNavCounts();
  }
}

function paintDevices() {
  const list = state.devices || [];
  const online = list.filter(d => d.status === 'device');
  // prune selection of serials no longer present / offline
  state.selected.forEach(s => { if (!online.find(d => d.serial === s)) state.selected.delete(s); });

  $('#dev-ct').textContent = `${list.length} всего · ${online.length} онлайн`;
  $('#nav-devices').textContent = list.length;

  // KPIs
  const unauth = list.filter(d => d.status !== 'device').length;
  const avgBatt = online.length ? Math.round(online.reduce((a,d)=>a+(+d.battery_level||0),0)/online.length) : null;
  $('#dev-kpis').innerHTML = `
    <div class="kpis">
      <div class="kpi g"><div class="kpi-head"><span class="dot"></span> Онлайн</div><div class="kpi-num">${online.length}</div><div class="kpi-foot">status == device</div></div>
      <div class="kpi y"><div class="kpi-head"><span class="dot"></span> Недоступно</div><div class="kpi-num">${unauth}</div><div class="kpi-foot">unauthorized / offline</div></div>
      <div class="kpi b"><div class="kpi-head"><span class="dot"></span> Скрипты</div><div class="kpi-num">${state.scripts ? state.scripts.length : '·'}</div><div class="kpi-foot">из .env</div></div>
      <div class="kpi"><div class="kpi-head"><span class="dot"></span> Средний заряд</div><div class="kpi-num">${avgBatt == null ? '·' : avgBatt + '<span style="font-size:16px;color:var(--muted)">%</span>'}</div><div class="kpi-foot">по онлайн-устройствам</div></div>
    </div>`;

  // selection bar
  paintSelbar();

  if (!list.length) {
    $('#dev-body').innerHTML = `<div class="empty-state"><svg class="ic"><use href="#i-phone"/></svg><b>Нет устройств</b><p>adb не видит подключённых устройств. Проверьте USB / Wi-Fi отладку и нажмите «Обновить».</p></div>`;
    return;
  }

  const rows = list.map(d => {
    const isDev = d.status === 'device';
    const on = state.selected.has(d.serial);
    let battCell = '<span class="mono" style="color:var(--muted)">—</span>';
    let tempCell = '<span class="mono" style="color:var(--muted)">—</span>';
    let ipCell   = '<span class="mono" style="color:var(--muted)">—</span>';
    let modelCell= `<span class="mono" style="color:var(--muted)">${esc(d.model || '—')}</span>`;
    let andCell  = '<span class="mono" style="color:var(--muted)">—</span>';
    if (isDev) {
      const lvl = +d.battery_level;
      const bcls = lvl < 15 ? 'crit' : lvl < 40 ? 'lo' : '';
      battCell = `<span class="batt ${bcls}"><span class="batt-bar"><i style="width:${Math.max(3,Math.min(100,lvl))}%"></i></span><span class="pct">${isNaN(lvl)?'?':lvl+'%'}</span></span>`;
      const t = +d.battery_temp / 10;
      const tcls = t >= 45 ? 'hot' : t >= 40 ? 'warm' : '';
      tempCell = `<span class="temp ${tcls}">${isNaN(t)?'?':t.toFixed(1)+'°'}</span>`;
      ipCell   = d.ip ? `<span class="mono" style="color:var(--text2)">${esc(d.ip)}</span>` : '<span class="mono" style="color:var(--muted)">—</span>';
      modelCell= `<span class="mono" style="color:var(--text-hi)">${esc(d.model_name || d.model || '—')}</span>`;
      andCell  = `<span class="mono" style="color:var(--text2)">${esc(d.android_version || '—')}</span>`;
    }
    return `
      <tr class="${isDev ? 'selectable' : 'dim'} ${on ? 'sel' : ''}" data-serial="${esc(d.serial)}" data-dev="${isDev}">
        <td style="width:34px"><span class="check ${on?'on':''} ${isDev?'':'disabled'}"></span></td>
        <td><div class="serial">${esc(d.serial)}</div><div class="submeta">tid ${esc(d.transport_id || '?')}${d.product ? ' · '+esc(d.product) : ''}</div></td>
        <td style="width:120px"><span class="badge ${esc(d.status)}">${esc(statusLabel(d.status))}</span></td>
        <td>${modelCell}</td>
        <td style="width:70px">${andCell}</td>
        <td style="width:130px">${ipCell}</td>
        <td style="width:120px">${battCell}</td>
        <td style="width:70px">${tempCell}</td>
      </tr>`;
  }).join('');

  $('#dev-body').innerHTML = `
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th><span class="check ${allOnlineSelected()?'on':''}" id="dev-all"></span></th>
          <th>Serial</th><th>Статус</th><th>Модель</th><th>Android</th><th>IP (wlan0)</th><th>Батарея</th><th>Темп.</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;

  // wire row selection
  $$('#dev-body tbody tr').forEach(tr => {
    if (tr.dataset.dev !== 'true') return;
    tr.onclick = () => {
      const s = tr.dataset.serial;
      state.selected.has(s) ? state.selected.delete(s) : state.selected.add(s);
      paintDevices();
    };
  });
  const all = $('#dev-all');
  if (all) all.onclick = (e) => {
    e.stopPropagation();
    if (allOnlineSelected()) state.selected.clear();
    else state.devices.filter(d=>d.status==='device').forEach(d=>state.selected.add(d.serial));
    paintDevices();
  };
}

function allOnlineSelected() {
  const online = (state.devices||[]).filter(d=>d.status==='device');
  return online.length > 0 && online.every(d => state.selected.has(d.serial));
}

function paintSelbar() {
  const box = $('#dev-selbar');
  if (!box) return;
  const n = state.selected.size;
  if (!n) { box.innerHTML = ''; return; }
  box.innerHTML = `
    <div class="selbar">
      <span class="n">Выбрано <b>${n}</b> устройств${plural(n)}</span>
      <div class="spacer"></div>
      ${scriptSelectHtml('selbar-script')}
      <button class="btn btn-primary" id="selbar-run"><svg class="ic"><use href="#i-play"/></svg> Запустить</button>
      <button class="btn btn-sm" id="selbar-clear">Сбросить</button>
    </div>`;
  $('#selbar-clear').onclick = () => { state.selected.clear(); paintDevices(); };
  $('#selbar-run').onclick = () => {
    const script = $('#selbar-script').value;
    launchJob(script, [...state.selected]);
  };
}

function statusLabel(s) {
  return { device: 'online', unauthorized: 'unauthorized', offline: 'offline' }[s] || s;
}

/* ============================================================
   VIEW: JOBS (launcher + live streams)
   ============================================================ */
async function syncJobsFromServer() {
  try {
    const serverJobs = await apiJson('/jobs');
    const serverJobIds = new Set(serverJobs.map(j => j.job_id));

    // Remove jobs that no longer exist on server (old jobs from localStorage)
    state.jobs = state.jobs.filter(j => {
      // Keep jobs that exist on server OR are still running locally
      return serverJobIds.has(j.job_id) || j.status === 'running';
    });

    // Merge server jobs with local jobs
    serverJobs.forEach(sj => {
      const existingJob = state.jobs.find(j => j.job_id === sj.job_id);
      if (!existingJob) {
        // New job from server (e.g., created by scheduler)
        const job = {
          job_id: sj.job_id,
          script: sj.script,
          devices: sj.devices,
          created: Date.now(), // We don't know exact time, use now
          status: sj.status === 'running' ? 'running' : 'exited',
          exitCode: sj.exit_code
        };
        state.jobs.unshift(job);
        // Auto-open stream for running jobs
        if (job.status === 'running') {
          openStream(job.job_id);
        }
      } else {
        // Update status if changed
        if (sj.status === 'exited' && existingJob.status === 'running') {
          existingJob.status = 'exited';
          existingJob.exitCode = sj.exit_code;
        }
      }
    });
    saveJobs();
  } catch (e) {
    console.warn('[gdash] Failed to sync jobs from server:', e);
  }
}

function renderJobs() {
  const root = $('#view-jobs');
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Задачи <span class="ct" id="job-ct"></span></h1>
        <div class="page-sub">Запуск скрипта как процесса на устройствах. Логи стримятся в реальном времени (SSE). id задач хранятся локально в браузере.</div>
      </div>
      <div class="head-spacer"></div>
      <div class="head-actions">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer;user-select:none">
          <input type="checkbox" id="job-auto-refresh" ${state.autoRefresh ? 'checked' : ''}>
          <span>Автообновление</span>
        </label>
      </div>
    </div>
    <div class="section-head">запустить</div>
    <div class="panel"><div class="launcher" id="job-launcher"></div></div>
    <div class="section-head">активные и недавние <div class="actions"><button class="btn btn-sm" id="job-clear-done">Очистить завершённые</button></div></div>
    <div class="jobs" id="job-list"></div>
  `;
  $('#job-clear-done').onclick = clearFinishedJobs;
  $('#job-auto-refresh').onchange = (e) => {
    state.autoRefresh = e.target.checked;
    localStorage.setItem('gdash.autoRefresh', state.autoRefresh);
    toast(state.autoRefresh ? 'Автообновление включено' : 'Автообновление выключено', 'ok');
  };
  paintLauncher();
  // Sync jobs from server first, then paint
  syncJobsFromServer().then(() => paintJobs());
  // make sure devices are available for the launcher chips
  if (state.devices === null) loadDevices().then(() => { if (state.route==='jobs') paintLauncher(); });
}

function paintLauncher() {
  const box = $('#job-launcher');
  if (!box) return;
  const online = (state.devices || []).filter(d => d.status === 'device');
  const chips = online.length
    ? online.map(d => `<span class="dchip" data-serial="${esc(d.serial)}"><span class="d"></span>${esc(d.serial)}</span>`).join('')
    : `<span class="hint-inline">нет онлайн-устройств — обновите вкладку «Устройства»</span>`;
  box.innerHTML = `
    <label class="fld"><span class="k">скрипт</span>${scriptSelectHtml('launch-script')}</label>
    <div class="fld grow">
      <span class="k">устройства <span style="color:var(--text2)" id="launch-count"></span></span>
      <div class="device-pick" id="launch-devices">${chips}</div>
    </div>
    <button class="btn btn-primary" id="launch-go"><svg class="ic"><use href="#i-play"/></svg> Запустить</button>
  `;
  const picked = new Set();
  const sync = () => { $('#launch-count').textContent = picked.size ? `· ${picked.size}` : ''; };
  $$('#launch-devices .dchip').forEach(ch => {
    ch.onclick = () => {
      const s = ch.dataset.serial;
      if (picked.has(s)) { picked.delete(s); ch.classList.remove('on'); }
      else { picked.add(s); ch.classList.add('on'); }
      sync();
    };
  });
  $('#launch-go').onclick = () => launchJob($('#launch-script').value, [...picked]);
}

async function launchJob(script, devices) {
  if (!state.scripts || !state.scripts.length) { toast('Сначала подключитесь к API (нет списка скриптов)', 'err'); return; }
  if (!script) { toast('Выберите скрипт', 'err'); return; }
  if (!devices || !devices.length) { toast('Выберите устройства', 'err'); return; }

  try {
    // Create separate job for each device (parallel execution)
    const promises = devices.map(device =>
      apiJson('/jobs', jsonPost({ script, devices: [device] }))
    );
    const results = await Promise.all(promises);

    // Add all jobs to state
    results.forEach((result, idx) => {
      const job = {
        job_id: result.job_id,
        script,
        devices: [devices[idx]],
        created: Date.now(),
        status: 'running',
        exitCode: null
      };
      state.jobs.unshift(job);
      jobLogs[job.job_id] = [];
      openStream(job.job_id);
    });

    saveJobs();
    toast(`Запущено ${devices.length} задач${plural(devices.length)} · ${script}`, 'ok');
    state.selected.clear();
    go('jobs');
  } catch (e) {
    toast(`Не запустилось: ${e.detail || e.message}`, 'err');
  }
}

function paintJobs() {
  const box = $('#job-list');
  if (!box) return;
  const running = state.jobs.filter(j => j.status === 'running').length;
  $('#job-ct') && ($('#job-ct').textContent = `${state.jobs.length} всего · ${running} активн.`);
  updateNavCounts();

  if (!state.jobs.length) {
    box.innerHTML = `<div class="empty-state"><svg class="ic"><use href="#i-terminal"/></svg><b>Пока пусто</b><p>Запущенные задачи появятся здесь с живым логом. id сохраняются между перезагрузками страницы.</p></div>`;
    return;
  }
  box.innerHTML = state.jobs.map(jobCardHtml).join('');
  state.jobs.forEach(j => wireJobCard(j.job_id));
}

function jobCardHtml(j) {
  const live = j.status === 'running';
  const badge = jobBadge(j);
  const dev = j.devices && j.devices.length ? j.devices.join(', ') : 'без устройств';
  const logs = jobLogs[j.job_id];
  const logHtml = logs && logs.length
    ? logs.map(l => `<span class="ln ${l.cls||''}">${esc(l.text)}</span>`).join('')
    : `<span class="empty">${live ? 'ожидаю вывод…' : 'лог не загружен — нажмите «Подключить» чтобы повторить стрим (replay с начала)'}</span>`;
  return `
    <div class="job ${live ? 'live' : ''}" data-job="${esc(j.job_id)}">
      <div class="job-head">
        <div class="job-head-row">
          <span class="jscript">${esc(j.script)}</span>
          ${badge}
        </div>
        <div class="jdev" title="${esc(dev)}">${esc(dev)}</div>
        <div class="jid">${esc(j.job_id)}</div>
        <div class="job-head-actions">
          ${live
            ? `<button class="btn btn-danger btn-sm" data-act="kill" style="width:100%"><svg class="ic"><use href="#i-stop"/></svg> Стоп</button>`
            : `<button class="btn btn-sm" data-act="reconnect" style="flex:1"><svg class="ic"><use href="#i-link"/></svg> Подключить</button>
               <button class="btn btn-sm" data-act="remove"><svg class="ic"><use href="#i-x"/></svg></button>`}
        </div>
      </div>
      <div class="job-log" data-log="${esc(j.job_id)}">${logHtml}</div>
    </div>`;
}

function jobBadge(j) {
  if (j.status === 'running') return `<span class="badge running">running</span>`;
  if (j.status === 'killed')  return `<span class="badge killed">killed · ${j.exitCode}</span>`;
  if (j.status === 'failed')  return `<span class="badge failed">exit ${j.exitCode}</span>`;
  if (j.status === 'exited')  return `<span class="badge exited">exit 0</span>`;
  return `<span class="badge exited">${esc(j.status)}</span>`;
}

function wireJobCard(jobId) {
  const card = $(`.job[data-job="${cssEsc(jobId)}"]`);
  if (!card) return;
  const kill = card.querySelector('[data-act="kill"]');
  if (kill) kill.onclick = () => killJob(jobId, kill);
  const rec = card.querySelector('[data-act="reconnect"]');
  if (rec) rec.onclick = () => { jobLogs[jobId] = []; openStream(jobId); };
  const rm = card.querySelector('[data-act="remove"]');
  if (rm) rm.onclick = () => removeJob(jobId);
}

async function killJob(jobId, btn) {
  btn.disabled = true;
  btn.innerHTML = `<svg class="ic spin"><use href="#i-refresh"/></svg> Останавливаю…`;
  try {
    await apiJson(`/jobs/${jobId}/kill`, { method: 'POST' });
    toast('Сигнал остановки отправлен', 'ok');
    // exit event will arrive via the stream and flip the status
  } catch (e) {
    toast(`Не удалось остановить: ${e.detail || e.message}`, 'err');
    btn.disabled = false;
    btn.innerHTML = `<svg class="ic"><use href="#i-stop"/></svg> Стоп`;
  }
}

function removeJob(jobId) {
  closeStream(jobId);
  // Delete from server first
  api(`/jobs/${jobId}`, { method: 'DELETE' })
    .then(() => {
      // Then delete locally
      state.jobs = state.jobs.filter(j => j.job_id !== jobId);
      delete jobLogs[jobId];
      saveJobs();
      paintJobs();
      toast('Задача удалена', 'ok');
    })
    .catch(e => {
      console.warn('[gdash] Failed to delete job on server:', e);
      // Delete locally anyway (job might not exist on server)
      state.jobs = state.jobs.filter(j => j.job_id !== jobId);
      delete jobLogs[jobId];
      saveJobs();
      paintJobs();
    });
}

async function clearFinishedJobs() {
  // Clear on server first
  try {
    await api('/jobs/completed', { method: 'DELETE' });
  } catch (e) {
    console.warn('[gdash] Failed to clear jobs on server:', e);
  }
  // Clear locally
  state.jobs.filter(j => j.status !== 'running').forEach(j => { closeStream(j.job_id); delete jobLogs[j.job_id]; });
  state.jobs = state.jobs.filter(j => j.status === 'running');
  saveJobs();
  paintJobs();
  toast('Завершённые задачи удалены', 'ok');
}

/* ---- SSE stream management ---- */
function openStream(jobId) {
  closeStream(jobId);
  if (!jobLogs[jobId]) jobLogs[jobId] = [];
  let es;
  try { es = new EventSource(baseUrl() + `/jobs/${jobId}/stream`); }
  catch (e) { appendLog(jobId, '[gdash] не смог открыть стрим: ' + e.message, 'exit-bad'); return; }
  streams[jobId] = es;

  es.onmessage = (e) => {
    const cls = /^start \[/.test(e.data) ? 'sys' : '';
    appendLog(jobId, e.data, cls);
  };
  es.addEventListener('exit', (e) => {
    const code = parseInt(e.data, 10);
    appendLog(jobId, `── exit ${e.data} ──`, code === 0 ? 'exit-ok' : 'exit-bad');
    setJobExit(jobId, code);
    closeStream(jobId);
  });
  es.onerror = () => {
    // EventSource auto-retries while CONNECTING; only treat CLOSED as fatal
    if (es.readyState === EventSource.CLOSED) {
      const job = state.jobs.find(j => j.job_id === jobId);
      if (job && job.status === 'running') {
        appendLog(jobId, '[gdash] стрим закрыт сервером (job не найден? backend перезапущен?)', 'exit-bad');
        job.status = 'unknown'; saveJobs(); paintJobs();
      }
      closeStream(jobId);
    }
  };
}
function closeStream(jobId) {
  if (streams[jobId]) { try { streams[jobId].close(); } catch {} delete streams[jobId]; }
}
function appendLog(jobId, text, cls) {
  if (!jobLogs[jobId]) jobLogs[jobId] = [];
  jobLogs[jobId].push({ text, cls });
  if (jobLogs[jobId].length > 2000) jobLogs[jobId].shift();
  // incremental DOM append (don't repaint the whole list on every line)
  const logEl = $(`.job-log[data-log="${cssEsc(jobId)}"]`);
  if (logEl) {
    if (logEl.querySelector('.empty')) logEl.innerHTML = '';
    const span = document.createElement('span');
    span.className = 'ln ' + (cls || '');
    span.textContent = text;
    const atBottom = logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 40;
    logEl.appendChild(span);
    if (atBottom) logEl.scrollTop = logEl.scrollHeight;
  }
}
function setJobExit(jobId, code) {
  const job = state.jobs.find(j => j.job_id === jobId);
  if (!job) return;
  job.exitCode = code;
  job.status = code === 0 ? 'exited' : code < 0 ? 'killed' : 'failed';
  saveJobs();
  paintJobs();
}

/* ============================================================
   VIEW: SCHEDULES
   ============================================================ */
async function renderSchedules() {
  const root = $('#view-schedules');
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Расписания <span class="ct" id="sch-ct"></span></h1>
        <div class="page-sub">Cron-задачи. При срабатывании скрипт запускается на всех свободных онлайн-устройствах. Хранятся на сервере (переживают перезапуск API).</div>
      </div>
      <div class="head-spacer"></div>
      <div class="head-actions"><button class="btn" id="sch-refresh"><svg class="ic"><use href="#i-refresh"/></svg> Обновить</button></div>
    </div>
    <div class="section-head">новое расписание</div>
    <div class="panel"><div class="launcher" id="sch-form"></div></div>
    <div class="section-head">активные</div>
    <div id="sch-body"></div>
  `;
  $('#sch-refresh').onclick = () => loadSchedules(true);
  paintSchedForm();
  if (state.schedules === null) { loadSchedules(); $('#sch-body').innerHTML = loadingBox('Загружаю…'); }
  else paintSchedules();
}

function paintSchedForm() {
  const box = $('#sch-form');
  if (!box) return;
  box.innerHTML = `
    <label class="fld"><span class="k">скрипт</span>${scriptSelectHtml('sch-script')}</label>
    <label class="fld"><span class="k">мин. интервал (сек)</span><input class="inp" id="sch-min" type="number" min="1" value="300" style="width:130px"></label>
    <label class="fld"><span class="k">макс. интервал (сек)</span><input class="inp" id="sch-max" type="number" min="1" value="900" style="width:130px"></label>
    <label class="fld"><span class="k">пресеты</span>
      <div class="device-pick">
        <span class="dchip" data-min="300" data-max="900">5–15 мин</span>
        <span class="dchip" data-min="1800" data-max="3600">30–60 мин</span>
        <span class="dchip" data-min="3600" data-max="10800">1–3 ч</span>
      </div>
    </label>
    <div class="fld"><span class="k hint-inline" id="sch-preview"></span>
      <button class="btn btn-accent" id="sch-create"><svg class="ic"><use href="#i-plus"/></svg> Создать</button>
    </div>
  `;
  const min = $('#sch-min'), max = $('#sch-max');
  const upd = () => { $('#sch-preview').textContent = `≈ ${humanDur(+min.value)} – ${humanDur(+max.value)}`; };
  min.oninput = upd; max.oninput = upd; upd();
  $$('#sch-form .dchip').forEach(ch => ch.onclick = () => { min.value = ch.dataset.min; max.value = ch.dataset.max; upd(); });
  $('#sch-create').onclick = createSchedule;
}

async function createSchedule() {
  const script = $('#sch-script').value;
  const interval_min = +$('#sch-min').value, interval_max = +$('#sch-max').value;
  if (!script) { toast('Выберите скрипт', 'err'); return; }
  if (!(interval_min > 0) || !(interval_max >= interval_min)) { toast('Проверьте интервалы (max ≥ min > 0)', 'err'); return; }
  try {
    await apiJson('/schedules', jsonPost({ script, interval_min, interval_max }));
    toast('Расписание создано', 'ok');
    loadSchedules();
  } catch (e) { toast(`Не создалось: ${e.detail || e.message}`, 'err'); }
}

async function loadSchedules(announce) {
  $('#sch-body') && ($('#sch-body').innerHTML = loadingBox('Загружаю…'));
  try {
    state.schedules = await apiJson('/schedules');
    setConn('ok');
    if (announce) toast(`Расписаний: ${state.schedules.length}`, 'ok');
    if (state.route === 'schedules') paintSchedules();
    updateNavCounts();
  } catch (e) {
    state.schedules = null; setConn('err');
    if (state.route === 'schedules') $('#sch-body').innerHTML = errorBox(e);
  }
}

function paintSchedules() {
  const list = state.schedules || [];
  $('#sch-ct') && ($('#sch-ct').textContent = `${list.length}`);
  $('#nav-schedules').textContent = list.length;
  const body = $('#sch-body');
  if (!body) return;
  if (!list.length) { body.innerHTML = `<div class="empty-state"><svg class="ic"><use href="#i-clock"/></svg><b>Нет расписаний</b><p>Создайте периодическую задачу выше — она будет запускать скрипт на свободных устройствах с джиттером.</p></div>`; return; }
  body.innerHTML = `<div class="sched-grid">${list.map(s => `
    <div class="sched" data-id="${esc(s.id)}">
      <button class="btn btn-danger btn-sm del" data-act="del"><svg class="ic"><use href="#i-trash"/></svg></button>
      <div class="stop"><svg class="ic" style="width:14px;height:14px;color:var(--green)"><use href="#i-clock"/></svg> ${esc(s.script)}</div>
      <div class="interval">
        <div class="iv"><div class="k">min</div><div class="v">${s.interval_min}<small>с</small></div></div>
        <div class="iv"><div class="k">max</div><div class="v">${s.interval_max}<small>с</small></div></div>
      </div>
      <div class="sid">≈ ${humanDur(s.interval_min)} – ${humanDur(s.interval_max)} · id ${esc(s.id)}</div>
    </div>`).join('')}</div>`;
  $$('#sch-body .sched').forEach(card => {
    card.querySelector('[data-act="del"]').onclick = () => deleteSchedule(card.dataset.id);
  });
}

async function deleteSchedule(id) {
  try {
    await apiJson(`/schedules/${id}`, { method: 'DELETE' });
    toast('Расписание удалено', 'ok');
    state.schedules = (state.schedules || []).filter(s => s.id !== id);
    paintSchedules();
  } catch (e) { toast(`Не удалось удалить: ${e.detail || e.message}`, 'err'); }
}

/* ============================================================
   VIEW: SETTINGS
   ============================================================ */
function renderSettings() {
  const root = $('#view-settings');
  root.innerHTML = `
    <div class="page-head"><div><h1>Настройки</h1><div class="page-sub">Адрес API и локальное состояние браузера.</div></div></div>
    <div class="panel" style="padding:4px 18px">
      <div class="set-row">
        <div class="left"><b>Адрес API</b><p>Базовый URL backend-сервера. Сохраняется в localStorage.</p></div>
        <div class="right" style="display:flex;gap:8px;max-width:440px">
          <input class="inp" id="set-base" style="flex:1" spellcheck="false" value="${esc(state.base)}">
          <button class="btn btn-accent" id="set-save">Сохранить</button>
        </div>
      </div>
      <div class="set-row">
        <div class="left"><b>Соединение</b><p>Проверка через <span class="mono">GET /scripts</span>.</p></div>
        <div class="right" style="display:flex;align-items:center;gap:12px">
          <button class="btn" id="set-check"><svg class="ic"><use href="#i-power"/></svg> Проверить</button>
          <span class="hint-inline" id="set-conn-text"></span>
        </div>
      </div>
      <div class="set-row">
        <div class="left"><b>Сохранённые задачи</b><p>id задач хранятся локально, т.к. API не отдаёт их списком. После перезапуска backend они становятся невалидными (404).</p></div>
        <div class="right" style="display:flex;align-items:center;gap:12px">
          <span class="hint-inline" id="set-jobs-count"></span>
          <button class="btn btn-danger" id="set-clear-jobs"><svg class="ic"><use href="#i-trash"/></svg> Очистить список</button>
        </div>
      </div>
      <div class="set-row">
        <div class="left"><b>CORS</b><p>Если backend на другом хосте/порту и не настроен <span class="mono">CORSMiddleware</span> — браузер заблокирует запросы. Это видно как «нет связи».</p></div>
        <div class="right"><span class="hint-inline">запросы идут напрямую из браузера в API.</span></div>
      </div>
    </div>
  `;
  const setJobs = () => $('#set-jobs-count').textContent = `${state.jobs.length} задач в localStorage`;
  setJobs();
  $('#set-conn-text').textContent = state.conn === 'ok' ? '✓ на связи' : state.conn === 'err' ? '✕ нет связи' : '—';
  $('#set-save').onclick = () => { applyBase($('#set-base').value); };
  $('#set-check').onclick = async () => { const ok = await checkConn(); $('#set-conn-text').textContent = ok ? '✓ на связи' : '✕ нет связи'; if (ok) refreshActive(); };
  $('#set-clear-jobs').onclick = () => {
    Object.keys(streams).forEach(closeStream);
    state.jobs = []; saveJobs(); setJobs(); updateNavCounts();
    toast('Список задач очищен', 'ok');
  };
}

/* ============================================================
   shared bits
   ============================================================ */
function scriptSelectHtml(id) {
  if (!state.scripts) return `<select class="sel" id="${id}" disabled><option>нет связи</option></select>`;
  if (!state.scripts.length) return `<select class="sel" id="${id}" disabled><option>нет скриптов</option></select>`;
  return `<select class="sel" id="${id}">${state.scripts.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join('')}</select>`;
}

function loadingBox(msg) {
  return `<div class="empty-state"><svg class="ic spin"><use href="#i-refresh"/></svg><b>${esc(msg)}</b><p>Запрос к ${esc(baseUrl())}</p></div>`;
}
function errorBox(e) {
  const code = e.status ? `HTTP ${e.status}` : 'offline';
  return `<div class="empty-state err"><svg class="ic"><use href="#i-alert"/></svg><b>Ошибка запроса</b><p>${esc(baseUrl())}${esc(e.path||'')}</p><div class="errmsg">${esc(code)} · ${esc(e.detail || e.message)}</div></div>`;
}

function humanDur(sec) {
  if (!sec || sec < 0) return '0с';
  if (sec < 60) return sec + 'с';
  if (sec < 3600) { const m = sec/60; return (Number.isInteger(m)?m:m.toFixed(1)) + ' мин'; }
  const h = sec/3600; return (Number.isInteger(h)?h:h.toFixed(1)) + ' ч';
}
function plural(n) { const d = n % 10, dd = n % 100; if (d===1 && dd!==11) return 'о'; if (d>=2&&d<=4&&(dd<10||dd>=20)) return 'а'; return ''; }
function cssEsc(s) { return String(s).replace(/["\\]/g, '\\$&'); }

function updateNavCounts() {
  const running = state.jobs.filter(j => j.status === 'running').length;
  const el = $('#nav-jobs');
  el.textContent = running || state.jobs.length;
  el.classList.toggle('run', running > 0);
  if (state.devices) $('#nav-devices').textContent = state.devices.length;
  if (state.schedules) $('#nav-schedules').textContent = state.schedules.length;
}

function refreshActive() {
  if (state.route === 'devices') loadDevices();
  else if (state.route === 'schedules') loadSchedules();
  else if (state.route === 'jobs') paintLauncher();
}

function applyBase(val) {
  val = (val || '').trim();
  if (!val) return;
  if (!/^https?:\/\//.test(val)) val = 'http://' + val;
  state.base = val;
  localStorage.setItem(LS.base, val);
  $('#base-url').value = val;
  setConn('idle');
  checkConn().then(ok => { if (ok) toast('Подключено к ' + baseUrl().replace(/^https?:\/\//,''), 'ok'); refreshActive(); });
}

/* ============================================================
   boot
   ============================================================ */
function init() {
  $('#base-url').value = state.base;
  setConn('idle');

  // nav
  $$('.nav-item').forEach(n => n.onclick = (e) => { e.preventDefault(); go(n.dataset.route); });
  $('#conn-pill').onclick = () => checkConn().then(ok => { toast(ok ? 'На связи' : 'Нет связи с API', ok ? 'ok' : 'err'); refreshActive(); });
  $('#btn-refresh').onclick = refreshActive;

  // base url field
  const bf = $('#base-url');
  bf.onkeydown = (e) => { if (e.key === 'Enter') { applyBase(bf.value); bf.blur(); } };
  bf.onblur = () => { if (bf.value.trim() && bf.value.trim() !== state.base) applyBase(bf.value); };

  // hotkeys
  window.addEventListener('keydown', (e) => {
    const tag = (e.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'select' || tag === 'textarea') return;
    if (e.key === 'r' || e.key === 'к') refreshActive();
    if (e.key >= '1' && e.key <= '4') go(['devices','jobs','schedules','settings'][+e.key-1]);
  });

  // restore running job streams (server replays buffer from the start)
  state.jobs.filter(j => j.status === 'running').forEach(j => openStream(j.job_id));
  updateNavCounts();

  // Auto-sync jobs every 5 seconds when on jobs page (if enabled)
  setInterval(() => {
    if (state.route === 'jobs' && state.conn === 'ok' && state.autoRefresh) {
      syncJobsFromServer().then(() => paintJobs());
    }
  }, 5000);

  // initial route
  const start = (location.hash || '').replace('#','');
  go(VIEWS[start] ? start : 'devices');

  // first connection probe → then load the active view's data
  checkConn().then(ok => { if (ok) refreshActive(); });
}

document.addEventListener('DOMContentLoaded', init);
