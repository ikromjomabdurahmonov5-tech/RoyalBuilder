/* Umumiy yordamchilar: API, Telegram, mavzu, modal, ikonlar */
const tg = window.Telegram && window.Telegram.WebApp;
if (tg) { try { tg.ready(); tg.expand(); } catch (e) {} }
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => Number(n || 0).toLocaleString('ru-RU').replace(/\u00a0/g, ' ') + " so'm";
const pd = d => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(d) ? d : d + 'Z');
const fdate = d => d ? pd(d).toLocaleString('uz-UZ', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—';
const fday = d => d ? pd(d).toLocaleDateString('uz-UZ') : '—';
const ICONS = {
  home: 'M3 11l9-8 9 8M5 10v10h14V10', grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  bot: 'M12 8V4M8 4h8M5 8h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2zM9 13v2M15 13v2',
  wallet: 'M3 7h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7zM3 7l12-3v3M17 14h2',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M10 21a2 2 0 0 0 4 0',
  gift: 'M20 12v9H4v-9M2 7h20v5H2zM12 21V7M12 7H7.5a2.5 2.5 0 1 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 1 0 0-5C13 2 12 7 12 7z',
  help: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z', card: 'M2 5h20v14H2zM2 10h20',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  users: 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8',
  chart: 'M3 3v18h18M7 15l4-4 3 3 5-6', mega: 'M3 11v2a1 1 0 0 0 1 1h3l8 5V5L7 10H4a1 1 0 0 0-1 1zM19 8a5 5 0 0 1 0 8',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', box: 'M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01', key: 'M21 2l-2 2m-7.6 7.6a5.5 5.5 0 1 1-7.8 7.8 5.5 5.5 0 0 1 7.8-7.8zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  plus: 'M12 5v14M5 12h14', play: 'M5 3l14 9-14 9z', stop: 'M6 6h12v12H6z', refresh: 'M23 4v6h-6M1 20v-6h6M3.5 9a9 9 0 0 1 15-3.4L23 10M1 14l4.5 4.4A9 9 0 0 0 20.5 15',
  trash: 'M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6', file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h8',
  check: 'M20 6L9 17l-5-5', x: 'M18 6L6 18M6 6l12 12', upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12',
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3', back: 'M19 12H5M12 19l-7-7 7-7', more: 'M5 12h.01M12 12h.01M19 12h.01', edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
  eye: 'M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', copy: 'M9 9h11v11H9zM5 15H4V4h11v1', send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z'
};
const ic = n => `<svg class="ic" viewBox="0 0 24 24"><path d="${ICONS[n] || ''}"/></svg>`;

/* ---------- API ---------- */
const API = { token: '' };
async function login() {
  const init = (tg && tg.initData) || '';
  const dev = new URLSearchParams(location.search).get('dev');
  let r;
  if (init) r = await fetch('/api/auth/telegram', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ init_data: init }) });
  else if (dev) r = await fetch('/api/auth/dev', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tg_id: +dev, first_name: 'Dev' }) });
  else throw new Error('NOTG');
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || 'Kirish xatosi');
  API.token = d.token;
  return d.user;
}
async function api(path, o = {}) {
  const h = {};
  if (API.token) h.Authorization = 'Bearer ' + API.token;
  let body;
  if (o.json !== undefined) { h['Content-Type'] = 'application/json'; body = JSON.stringify(o.json); } else if (o.form) body = o.form;
  const r = await fetch(path, { method: o.method || (body !== undefined ? 'POST' : 'GET'), headers: h, body });
  if (r.status === 401 && !o.retry) { await login(); return api(path, { ...o, retry: 1 }); }
  if (o.blob) { if (!r.ok) throw new Error('Fayl topilmadi'); return r.blob(); }
  const d = await r.json().catch(() => null);
  if (!r.ok) throw new Error(d && typeof d.detail === 'string' ? d.detail : "Ma'lumotlar noto'g'ri yoki server xatosi");
  return d;
}

/* ---------- UI ---------- */
function toast(msg, kind = '') {
  const t = document.createElement('div');
  t.className = 'toast ' + kind; t.textContent = msg; document.body.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}
function modal(html, wide) {
  closeModal();
  const m = document.createElement('div');
  m.className = 'modal' + (wide ? ' wide' : ''); m.id = 'modal';
  m.innerHTML = `<div>${html}</div>`;
  m.addEventListener('click', e => { if (e.target === m) closeModal(); });
  document.body.appendChild(m);
  return m;
}
const closeModal = () => { const m = $('#modal'); if (m) m.remove(); };
function ask(text, ok = 'Ha') {
  return new Promise(res => {
    const m = modal(`<h3>${esc(text)}</h3><div class="row" style="margin-top:16px"><button class="btn pri" id="ask-ok">${esc(ok)}</button><button class="btn" id="ask-no">Bekor qilish</button></div>`);
    $('#ask-ok', m).onclick = () => { closeModal(); res(true); };
    $('#ask-no', m).onclick = () => { closeModal(); res(false); };
  });
}
function applyTheme(t) {
  const th = t === 'system' || !t ? (window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark') : t;
  document.documentElement.dataset.theme = th;
  if (tg) { try { tg.setHeaderColor(th === 'light' ? '#f3f3fb' : '#0a0a14'); tg.setBackgroundColor(th === 'light' ? '#f3f3fb' : '#0a0a14'); } catch (e) {} }
}
async function guard(fn, btn) {
  if (btn) btn.disabled = true;
  try { return await fn(); } catch (e) { toast(e.message, 'err'); } finally { if (btn) btn.disabled = false; }
}
const copyText = async t => { try { await navigator.clipboard.writeText(t); toast('Nusxalandi', 'ok'); } catch (e) { toast(t); } };
const spinner = '<div class="spin"></div>';
const empty = (icon, text) => `<div class="empty">${ic(icon)}<p>${esc(text)}</p></div>`;
const fileToForm = (form) => new FormData(form);
async function blobModal(path, title) {
  try { const b = await api(path, { blob: true }); const u = URL.createObjectURL(b); modal(`<h3>${esc(title)}</h3><img src="${u}" style="width:100%;border-radius:12px">`); } catch (e) { toast(e.message, 'err'); }
}
const STATUS = { running: ['Ishlayapti', 'b-ok'], starting: ['Ishga tushmoqda', 'b-warn'], stopped: ["To'xtatilgan", 'b-p'], expired: ['Obuna tugagan', 'b-bad'], error: ['Xato', 'b-bad'] };
const sbadge = s => `<span class="badge ${(STATUS[s] || ['', ''])[1]}">${esc((STATUS[s] || [s])[0])}</span>`;
const PAY = { pending: ['Kutilmoqda', 'b-warn'], approved: ['Tasdiqlangan', 'b-ok'], rejected: ['Rad etilgan', 'b-bad'] };
const pbadge = s => `<span class="badge ${PAY[s][1]}">${PAY[s][0]}</span>`;
