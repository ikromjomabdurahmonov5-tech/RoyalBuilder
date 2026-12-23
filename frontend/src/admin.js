/* Super Admin Web App */
const S = { me: null, adm: null, timer: null, cache: {} };
const SECTIONS = [['dashboard', 'Dashboard', 'chart', 'stats'], ['templates', 'Bot shablonlari', 'box', 'templates'], ['users', 'Foydalanuvchilar', 'users', 'users'],
  ['bots', 'Botlar', 'bot', 'bots'], ['payments', "To'lovlar", 'card', 'payments'], ['broadcasts', 'Reklama', 'mega', 'broadcast'], ['forced', 'Majburiy obuna', 'shield', 'forced'],
  ['referrals', 'Referallar', 'gift', 'stats'], ['support', 'Support', 'help', 'support'], ['admins', 'Adminlar', 'key', 'admins'], ['logs', 'Loglar', 'list', 'settings'], ['settings', 'Sozlamalar', 'settings', 'settings']];
const can = p => S.adm.is_super || S.adm.perms.includes(p);
const allowed = () => SECTIONS.filter(s => can(s[3]));
const nav = h => { location.hash = '#/' + h; };
const route = () => { const p = (location.hash.slice(2) || 'dashboard').split('/'); return { page: p[0], id: p[1] }; };
const pages = {}, afters = {};
const A = (path, json, method) => api('/api/admin' + path, json === undefined ? { method } : { json, method });

function shell() {
  const r = route().page, secs = allowed();
  $('#app').innerHTML = `<div class="shell"><aside class="side"><div class="brand"><div class="logo">${ic('shield')}</div>Admin</div>
  ${secs.map(([k, t, i]) => `<button class="nav ${r === k ? 'on' : ''}" data-go="${k}">${ic(i)}<span>${t}</span></button>`).join('')}<a class="nav" href="/">${ic('home')}<span>Foydalanuvchi ilovasi</span></a></aside>
  <div class="main"><header class="top"><div class="brand"><div class="logo">${ic('shield')}</div></div><div class="sp"></div><span class="badge b-p">${S.adm.is_super ? 'Super Admin' : 'Admin'}</span>
  <div class="avatar">${esc((S.me.first_name || 'A')[0].toUpperCase())}</div></header><main class="view" id="view">${spinner}</main></div>
  <nav class="bottom" style="overflow-x:auto;justify-content:flex-start">${secs.map(([k, t, i]) => `<button style="min-width:72px" class="${r === k ? 'on' : ''}" data-go="${k}">${ic(i)}${t.split(' ')[0]}</button>`).join('')}</nav></div>`;
}
async function render() {
  clearInterval(S.timer);
  if (!S.adm) return;
  let { page, id } = route();
  if (!allowed().some(s => s[0] === page)) { page = allowed()[0][0]; }
  shell();
  try { $('#view').innerHTML = await pages[page](id); } catch (e) { $('#view').innerHTML = empty('x', e.message); }
  if (afters[page]) afters[page](id);
}
const table = (cols, rows) => `<div class="tw card" style="padding:6px"><table><thead><tr>${cols.map(c => `<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.join('') || `<tr><td colspan="${cols.length}" class="mut">Ma'lumot yo'q</td></tr>`}</tbody></table></div>`;
const btn = (act, id, label, cls = '', extra = '') => `<button class="btn sm ${cls}" data-act="${act}" data-id="${id}" ${extra}>${label}</button>`;
const uname = u => esc(u.name || u.first_name || '') + (u.username ? ` <span class="mut">@${esc(u.username)}</span>` : '');

pages.dashboard = async () => {
  const s = await A('/stats'); const mx = Math.max(1, ...s.series.map(x => x.income)), mu = Math.max(1, ...s.series.map(x => x.users));
  const c = (t, v, i) => `<div class="card stat"><b>${v}</b><span>${t}</span></div>`;
  return `<h1>Dashboard</h1>${!s.isolated ? `<div class="card" style="border-color:var(--warn)">⚠️ Docker topilmadi: botlar izolyatsiyasiz (<b>${esc(s.runtime)}</b>) ishlayapti. Faqat sinov uchun!</div><br>` : ''}
  <div class="grid g4 keep">${c('Jami foydalanuvchilar', s.users_total)}${c('Bugungi', s.users_today)}${c('Faol (7 kun)', s.users_active)}${c('Kutilayotgan to\'lovlar', `${s.payments_pending} · ${money(s.payments_pending_sum)}`)}
  ${c('Jami botlar', s.bots_total)}${c('Ishlayotgan', s.bots_running)}${c("To'xtatilgan", s.bots_stopped)}${c('Sinovdagi', s.bots_trial)}
  ${c('Jami daromad', money(s.income_total))}${c('Bugungi daromad', money(s.income_today))}${c('Ochiq murojaatlar', s.tickets_open)}${c('Runtime', esc(s.runtime))}</div><br>
  <div class="grid g2"><div class="card"><h3>Daromad (14 kun)</h3><div class="chart" style="margin-bottom:22px">${s.series.map(x => `<div style="height:${Math.max(3, x.income / mx * 100)}%" title="${money(x.income)}"><small>${x.date}</small></div>`).join('')}</div></div>
  <div class="card"><h3>Yangi foydalanuvchilar (14 kun)</h3><div class="chart" style="margin-bottom:22px">${s.series.map(x => `<div style="height:${Math.max(3, x.users / mu * 100)}%" title="${x.users}"><small>${x.date}</small></div>`).join('')}</div></div></div>`;
};

/* ---- shablonlar ---- */
pages.templates = async () => {
  const t = await A('/templates'); S.cache.tpl = t;
  return `<div class="row between"><h1>Bot shablonlari</h1><button class="btn pri" data-act="tpl-form" data-id="0">${ic('plus')} Shablon qo'shish</button></div>
  ${table(['Nomi', 'Narxlar', 'Sinov', 'Fayllar', 'Botlar', 'Holat', ''], t.map(x => `<tr><td><b>${esc(x.name)}</b><div class="mut sm">v${x.version}</div></td><td class="sm">Yaratish: ${money(x.create_price)}<br>Oylik: ${money(x.monthly_price)}</td><td>${x.trial_days} kun</td>
  <td class="sm">${x.has_main ? '✅' : '❌'} main.py ${x.has_requirements ? '✅' : '➖'} req ${x.has_env ? '✅' : '➖'} .env</td><td>${x.bots}</td><td>${x.hidden ? '<span class="badge b-warn">Yashirin</span>' : '<span class="badge b-ok">Ko\'rinadi</span>'}</td>
  <td class="row">${btn('tpl-form', x.id, ic('edit'))}${btn('tpl-toggle', x.id, ic('eye'))}${btn('tpl-del', x.id, ic('trash'), 'bad')}</td></tr>`))}`;
};
/* ---- foydalanuvchilar ---- */
pages.users = async () => `<h1>Foydalanuvchilar</h1><div class="row"><input id="uq" placeholder="Ism, @username yoki Telegram ID" style="max-width:360px"><button class="btn" data-act="users-search">${ic('search')} Qidirish</button></div><br><div id="ulist">${spinner}</div>`;
afters.users = () => loadUsers('');
async function loadUsers(q) {
  const u = await A('/users?q=' + encodeURIComponent(q));
  $('#ulist').innerHTML = table(['ID', 'Foydalanuvchi', 'Balans', 'Botlar', "Ro'yxatdan", 'Holat', ''], u.map(x => `<tr><td>${x.tg_id}</td><td>${uname(x)}</td><td>${money(x.balance)}</td><td>${x.bots}</td><td class="sm">${fday(x.created_at)}</td>
  <td>${x.blocked ? '<span class="badge b-bad">Bloklangan</span>' : '<span class="badge b-ok">Faol</span>'}</td><td>${btn('user-open', x.id, ic('eye') + ' Ochish')}</td></tr>`));
}
/* ---- botlar ---- */
pages.bots = async () => `<h1>Botlar</h1><div class="row"><input id="bq" placeholder="@bot yoki egasi" style="max-width:260px"><select id="bs" style="max-width:200px"><option value="">Barcha holatlar</option>${Object.keys(STATUS).map(k => `<option value="${k}">${STATUS[k][0]}</option>`).join('')}</select><button class="btn" data-act="bots-search">${ic('search')}</button></div><br><div id="blist">${spinner}</div>`;
afters.bots = () => loadBots();
async function loadBots() {
  const b = await A(`/bots?q=${encodeURIComponent($('#bq').value)}&status=${$('#bs').value}`);
  $('#blist').innerHTML = table(['Bot', 'Egasi', 'Shablon', 'Holat', 'Muddati', ''], b.map(x => `<tr><td><b>@${esc(x.username)}</b></td><td class="sm">${esc(x.owner.name)} ${x.owner.username ? '@' + esc(x.owner.username) : ''}</td><td>${esc(x.template)}</td><td>${sbadge(x.status)}</td>
  <td class="sm">${fdate(x.until)}<br>${x.days_left} kun</td><td class="row">${btn('bot-stop', x.id, ic('stop'))}${btn('bot-restart', x.id, ic('refresh'))}${btn('bot-extend', x.id, ic('plus') + ' kun')}${btn('bot-logs', x.id, ic('file'))}</td></tr>`));
}
/* ---- to'lovlar ---- */
pages.payments = async id => {
  const status = id || 'pending';
  const [p, c] = await Promise.all([A('/payments?status=' + status), A('/card')]);
  return `<h1>To'lovlar</h1><div class="card"><h3>To'lov kartasi</h3><form data-form="card" class="grid g3"><div><label>Karta raqami</label><input name="card_number" value="${esc(c.card_number)}"></div><div><label>Karta egasi</label><input name="card_holder" value="${esc(c.card_holder)}"></div><div><label>Minimal summa</label><input name="min" type="number" value="${c.min}"></div><div><button class="btn pri">Saqlash</button></div></form></div><br>
  <div class="row">${['pending', 'approved', 'rejected', 'all'].map(k => `<button class="btn sm ${status === k ? 'pri' : ''}" data-go="payments/${k}">${{ pending: 'Kutilayotgan', approved: 'Tasdiqlangan', rejected: 'Rad etilgan', all: 'Hammasi' }[k]}</button>`).join('')}</div><br>
  ${table(['#', 'Foydalanuvchi', 'Summa', 'Holat', 'Sana', ''], p.map(x => `<tr><td>${x.id}</td><td>${uname(x.user)}</td><td><b>${money(x.amount)}</b></td><td>${pbadge(x.status)}${x.reason ? `<div class="mut sm">${esc(x.reason)}</div>` : ''}</td><td class="sm">${fdate(x.created_at)}</td>
  <td class="row">${btn('pay-receipt', x.id, ic('eye') + ' Chek')}${x.status === 'pending' ? btn('pay-ok', x.id, ic('check'), 'ok') + btn('pay-no', x.id, ic('x'), 'bad') : ''}</td></tr>`))}`;
};
/* ---- reklama ---- */
pages.broadcasts = async () => {
  const [b, t] = await Promise.all([A('/broadcasts'), A('/templates').catch(() => [])]); S.cache.tpl = t;
  return `<h1>Reklama</h1><div class="card"><form data-form="broadcast"><div class="grid g2"><div><label>Matn (HTML: &lt;b&gt;, &lt;i&gt;, &lt;a&gt;)</label><textarea name="text" id="bc-text" style="min-height:130px"></textarea>
  <label>Rasm yoki video</label><input name="media" type="file" accept="image/*,video/mp4"></div>
  <div><label>Kimga</label><select name="target" id="bc-target"><option value="all">Barcha foydalanuvchilarga</option><option value="template">Tanlangan bot egalariga</option></select>
  <div id="bc-tpl" style="display:none"><label>Shablon</label><select name="template_id">${t.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></div>
  <label>Inline tugmalar (har qatorda: Matn | https://havola)</label><textarea name="buttons_raw" placeholder="Saytga o'tish | https://example.com"></textarea></div></div><br>
  <button class="btn pri">${ic('plus')} Reklama yaratish</button></form></div><br>
  ${table(['#', 'Matn', 'Maqsad', 'Holat', 'Yuborildi', ''], b.map(x => `<tr><td>${x.id}</td><td class="sm">${esc((x.text || '(media)').slice(0, 60))}${x.media_type ? ' 📎' : ''}</td><td>${x.target === 'all' ? 'Hammaga' : 'Shablon #' + x.template_id}</td>
  <td><span class="badge ${x.status === 'done' ? 'b-ok' : x.status === 'running' ? 'b-warn' : ''}">${x.status}</span></td><td class="sm">${x.sent}/${x.total} <span class="neg">${x.failed ? '(' + x.failed + ' xato)' : ''}</span><div class="bar"><i style="width:${x.total ? Math.round((x.sent + x.failed) / x.total * 100) : 0}%"></i></div></td>
  <td class="row">${btn('bc-preview', x.id, ic('eye') + ' Preview')}${x.status === 'running' ? btn('bc-stop', x.id, ic('stop')) : x.status !== 'done' ? btn('bc-start', x.id, ic('play') + ' Boshlash', 'ok') : ''}</td></tr>`))}`;
};
afters.broadcasts = () => {
  const sel = $('#bc-target'); if (sel) sel.onchange = () => { $('#bc-tpl').style.display = sel.value === 'template' ? 'block' : 'none'; };
  S.timer = setInterval(async () => { if (route().page === 'broadcasts' && !$('#modal')) { const b = await A('/broadcasts').catch(() => []); if (b.some(x => x.status === 'running')) render(); } }, 4000);
};
/* ---- majburiy obuna ---- */
pages.forced = async () => {
  const [f, b] = await Promise.all([A('/forced'), can('bots') ? A('/bots') : []]);
  return `<h1>Majburiy obuna</h1><p class="mut">Asosiy bot kanalda <b>admin</b> bo'lishi kerak. «Butun platforma» — asosiy bot va Web App uchun; aniq bot tanlansa — shu botga FORCED_CHANNELS sifatida uzatiladi.</p>
  <div class="card"><form data-form="forced" class="row"><input name="chat" placeholder="@kanal yoki t.me/kanal" required style="max-width:260px"><input name="title" placeholder="Nomi (ixtiyoriy)" style="max-width:200px">
  <select name="bot_id" style="max-width:260px"><option value="">Butun platforma</option>${b.map(x => `<option value="${x.id}">@${esc(x.username)}</option>`).join('')}</select><button class="btn pri">${ic('plus')} Qo'shish</button></form></div><br>
  ${table(['Kanal', 'Nomi', 'Qayerda', ''], f.map(x => `<tr><td><b>${esc(x.chat)}</b></td><td>${esc(x.title)}</td><td>${x.bot_id ? 'Bot #' + x.bot_id : 'Butun platforma'}</td><td class="row">${btn('forced-edit', x.id, ic('edit'), '', `data-chat="${esc(x.chat)}" data-title="${esc(x.title)}" data-bot="${x.bot_id || ''}"`)}${btn('forced-del', x.id, ic('trash'), 'bad')}</td></tr>`))}`;
};
/* ---- referallar ---- */
pages.referrals = async () => {
  const r = await A('/referrals'); const s = S.adm.is_super || can('settings');
  return `<h1>Referallar</h1>${s ? `<div class="card"><form data-form="refbonus" class="row"><label style="margin:0">Bonus (so'm)</label><input name="ref_bonus" type="number" min="0" value="${r.bonus}" style="max-width:160px"><button class="btn pri">Saqlash</button></form></div><br>` : ''}
  <div class="grid g2"><div><h3>Eng faol taklif qiluvchilar</h3>${table(['Foydalanuvchi', 'Takliflar', 'Bonus'], r.top.map(x => `<tr><td>${esc(x.name)}</td><td>${x.count}</td><td>${money(x.bonus)}</td></tr>`))}</div>
  <div><h3>So'nggi takliflar</h3>${table(['Taklif qildi', 'Taklif qilingan', 'Holat'], r.list.slice(0, 30).map(x => `<tr><td>${esc(x.inviter)}</td><td>${esc(x.invited)}</td><td>${x.status === 'paid' ? `<span class="badge b-ok">+${money(x.bonus)}</span>` : '<span class="badge b-warn">Kutilmoqda</span>'}</td></tr>`))}</div></div>`;
};
/* ---- support ---- */
pages.support = async id => {
  if (id) {
    const t = await A('/tickets/' + id);
    return `<button class="btn sm" data-go="support">${ic('back')} Orqaga</button><br><br><div class="card"><div class="row between"><h2>#${t.id} ${esc(t.subject)} <span class="mut sm">${esc(t.user)}</span></h2><span class="badge">${esc(t.status)}</span></div>
    <div class="col">${t.messages.map(m => `<div class="msg ${m.staff ? 'staff' : ''}">${esc(m.text)}<div class="mut sm">${m.staff ? 'Support' : 'Foydalanuvchi'} · ${fdate(m.created_at)}</div></div>`).join('')}</div>
    <form data-form="tkreply" data-id="${t.id}"><label>Javob</label><textarea name="text" required></textarea><br><div class="row"><button class="btn pri">${ic('send')} Javob berish</button>${btn('tk-close', t.id, 'Yopish', 'bad')}</div></form></div>`;
  }
  const t = await A('/tickets?status=all');
  return `<h1>Support</h1>${table(['#', 'Mavzu', 'Foydalanuvchi', 'Holat', 'Yangilangan', ''], t.map(x => `<tr><td>${x.id}</td><td>${esc(x.subject)}</td><td>${esc(x.user)}</td><td><span class="badge ${x.status === 'open' ? 'b-warn' : ''}">${x.status}</span></td><td class="sm">${fdate(x.updated_at)}</td><td><button class="btn sm" data-go="support/${x.id}">${ic('eye')}</button></td></tr>`))}`;
};
/* ---- adminlar / loglar / sozlamalar ---- */
pages.admins = async () => {
  const a = await A('/admins'); S.cache.perms = a.perms;
  return `<h1>Adminlar va ruxsatlar</h1><div class="card"><form data-form="admin"><div class="row"><input name="tg_id" type="number" placeholder="Telegram ID" required style="max-width:220px"><input name="note" placeholder="Izoh" style="max-width:240px"></div>
  <label>Ruxsatlar</label><div class="row">${a.perms.map(p => `<label class="badge" style="margin:0;cursor:pointer"><input type="checkbox" name="perm" value="${p}" style="margin-right:6px">${p}</label>`).join('')}</div><br><button class="btn pri">Saqlash</button></form></div><br>
  ${table(['Telegram ID', 'Izoh', 'Ruxsatlar', ''], a.list.map(x => `<tr><td>${x.tg_id}</td><td>${esc(x.note)}</td><td class="sm">${x.perms.join(', ') || '—'}</td><td>${x.super ? '<span class="badge b-p">Super</span>' : btn('admin-del', x.tg_id, ic('trash'), 'bad')}</td></tr>`))}`;
};
pages.logs = async () => `<h1>Loglar</h1>${table(['Vaqt', 'Admin', 'Amal', 'Tafsilot'], (await A('/logs')).map(x => `<tr><td class="sm">${fdate(x.created_at)}</td><td>${x.admin}</td><td><span class="badge">${esc(x.action)}</span></td><td class="sm">${esc(x.detail)}</td></tr>`))}`;
pages.settings = async () => {
  const s = await A('/settings');
  return `<h1>Platforma sozlamalari</h1><div class="card"><form data-form="settings"><label>Platforma nomi</label><input name="platform_name" value="${esc(s.platform_name)}"><label>Referal bonusi (so'm)</label><input name="ref_bonus" type="number" min="0" value="${esc(s.ref_bonus)}">
  <label>Minimal to'ldirish summasi</label><input name="topup_min" type="number" min="1" value="${esc(s.topup_min)}"><label>Qo'llanma matni</label><textarea name="guide_text">${esc(s.guide_text)}</textarea><label>Support matni</label><textarea name="support_text">${esc(s.support_text)}</textarea><br><button class="btn pri">Saqlash</button></form></div>`;
};

/* ---------- amallar ---------- */
const lines = raw => raw.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [text, ...u] = l.split('|'); return { text: text.trim(), url: u.join('|').trim() }; });
function tplForm(id) {
  const t = (S.cache.tpl || []).find(x => x.id === +id) || { name: '', description: '', features: [], create_price: 0, trial_days: 3, monthly_price: 10000, hidden: false };
  modal(`<h2>${id > 0 ? 'Shablonni tahrirlash' : "Yangi shablon"}</h2><form data-form="tpl" data-id="${id}"><label>Nomi</label><input name="name" required value="${esc(t.name)}"><label>Tavsif</label><textarea name="description">${esc(t.description)}</textarea>
  <label>Funksiyalar (har qatorda bittadan)</label><textarea name="features">${esc((t.features || []).join('\n'))}</textarea>
  <div class="grid g3"><div><label>Yaratish narxi</label><input name="create_price" type="number" min="0" value="${t.create_price}"></div><div><label>Sinov (kun)</label><input name="trial_days" type="number" min="0" value="${t.trial_days}"></div><div><label>Oylik narx</label><input name="monthly_price" type="number" min="0" value="${t.monthly_price}"></div></div>
  <label>main.py ${id > 0 ? '(o\'zgartirish uchun)' : ''}</label><input name="main_py" type="file" accept=".py" ${id > 0 ? '' : 'required'}><label>requirements.txt</label><input name="requirements" type="file" accept=".txt"><label>.env konfiguratsiyasi</label><input name="env_file" type="file">
  <label>Rasm</label><input name="image" type="file" accept="image/*"><label><input type="checkbox" name="hidden" ${t.hidden ? 'checked' : ''}> Katalogda yashirish</label><br><button class="btn pri block">Saqlash</button></form>`);
}
const acts = {
  'tpl-form': el => tplForm(+el.dataset.id),
  async 'tpl-toggle'(el) { await A(`/templates/${el.dataset.id}/toggle`, {}); render(); },
  async 'tpl-del'(el) { if (await ask("Shablon o'chirilsinmi? (mavjud botlar ishlashda davom etadi)")) { await A('/templates/' + el.dataset.id, undefined, 'DELETE'); render(); } },
  'users-search': () => loadUsers($('#uq').value),
  async 'user-open'(el) {
    const u = await A('/users/' + el.dataset.id);
    modal(`<h2>${uname(u)}</h2><p class="mut">TG ID ${u.tg_id} · kod ${esc(u.ref_code)} · ${u.blocked ? '<span class="badge b-bad">Bloklangan</span>' : ''}</p><div class="stat card"><b>${money(u.balance)}</b><span>Balans</span></div>
    <form data-form="balance" data-id="${u.id}" class="row" style="margin-top:12px"><input name="delta" type="number" placeholder="+5000 yoki -2000" required style="max-width:170px"><input name="note" placeholder="Izoh" style="max-width:170px"><button class="btn pri sm">Balansni o'zgartirish</button></form>
    <div class="row" style="margin:12px 0">${btn('user-block', u.id, u.blocked ? 'Blokdan chiqarish' : 'Bloklash', u.blocked ? 'ok' : 'bad', `data-v="${u.blocked ? 0 : 1}"`)}</div>
    <h3>Botlari</h3>${u.bots_list.map(b => `<div class="row between sm"><span>@${esc(b.username)} · ${esc(b.template)}</span>${sbadge(b.status)}</div>`).join('') || '<p class="mut sm">Yo\'q</p>'}
    <h3 style="margin-top:12px">To'lovlar</h3>${u.payments.map(p => `<div class="row between sm"><span>${money(p.amount)} · ${fdate(p.created_at)}</span>${pbadge(p.status)}</div>`).join('') || '<p class="mut sm">Yo\'q</p>'}
    <h3 style="margin-top:12px">Operatsiyalar</h3>${u.transactions.slice(0, 10).map(t => `<div class="row between sm"><span>${esc(t.note || t.kind)}</span><span class="${t.delta > 0 ? 'pos' : 'neg'}">${t.delta > 0 ? '+' : ''}${t.delta}</span></div>`).join('')}`, true);
  },
  async 'user-block'(el) { await A(`/users/${el.dataset.id}/block`, { blocked: el.dataset.v === '1' }); closeModal(); toast('Bajarildi', 'ok'); loadUsers($('#uq') ? $('#uq').value : ''); },
  'bots-search': () => loadBots(),
  async 'bot-stop'(el) { await A(`/bots/${el.dataset.id}/stop`, {}); loadBots(); },
  async 'bot-restart'(el) { await A(`/bots/${el.dataset.id}/restart`, {}); toast('Qayta ishga tushirilmoqda', 'ok'); setTimeout(loadBots, 1500); },
  async 'bot-extend'(el) { const d = prompt('Necha kunga uzaytiramiz?', '30'); if (d && +d > 0) { await A(`/bots/${el.dataset.id}/extend`, { days: +d }); loadBots(); } },
  async 'bot-logs'(el) { const d = await A(`/bots/${el.dataset.id}/logs`); modal(`<h3>Loglar</h3><pre class="log">${esc(d.logs)}</pre>`, true); },
  'pay-receipt': el => blobModal(`/api/admin/payments/${el.dataset.id}/receipt`, 'Chek'),
  async 'pay-ok'(el) { if (await ask("To'lovni tasdiqlaysizmi? Balans to'ldiriladi.")) { await A(`/payments/${el.dataset.id}/approve`, {}); toast('Tasdiqlandi', 'ok'); render(); } },
  async 'pay-no'(el) { const r = prompt('Rad etish sababi:', "Chek mos kelmadi"); if (r !== null) { await A(`/payments/${el.dataset.id}/reject`, { reason: r }); render(); } },
  async 'bc-preview'(el) { await A(`/broadcasts/${el.dataset.id}/preview`, {}); toast('Preview o\'zingizga yuborildi', 'ok'); },
  async 'bc-start'(el) { if (await ask('Reklama yuborishni boshlaysizmi?')) { await A(`/broadcasts/${el.dataset.id}/start`, {}); render(); } },
  async 'bc-stop'(el) { await A(`/broadcasts/${el.dataset.id}/stop`, {}); render(); },
  async 'forced-del'(el) { if (await ask("Kanal o'chirilsinmi?")) { await A('/forced/' + el.dataset.id, undefined, 'DELETE'); render(); } },
  'forced-edit'(el) {
    modal(`<h3>Kanalni tahrirlash</h3><form data-form="forced-edit" data-id="${el.dataset.id}" data-bot="${el.dataset.bot}"><label>Kanal</label><input name="chat" value="${esc(el.dataset.chat)}" required><label>Nomi</label><input name="title" value="${esc(el.dataset.title)}"><br><button class="btn pri block">Saqlash</button></form>`);
  },
  async 'tk-close'(el) { await A(`/tickets/${el.dataset.id}/close`, {}); nav('support'); },
  async 'admin-del'(el) { if (await ask("Admin o'chirilsinmi?")) { await A('/admins/' + el.dataset.id, undefined, 'DELETE'); render(); } }
};
const forms = {
  async card(f) { await A('/card', { data: { card_number: f.elements.card_number.value, card_holder: f.elements.card_holder.value, min: +f.elements.min.value } }); toast('Saqlandi', 'ok'); },
  async tpl(f) {
    const fd = new FormData(f); fd.set('hidden', f.elements.hidden.checked ? 'true' : 'false');
    ['main_py', 'requirements', 'env_file', 'image'].forEach(k => { if (!f.elements[k].files.length) fd.delete(k); });
    const id = +f.dataset.id; await api('/api/admin/templates' + (id > 0 ? '/' + id : ''), { form: fd });
    closeModal(); toast('Saqlandi', 'ok'); render();
  },
  async balance(f) { const r = await A(`/users/${f.dataset.id}/balance`, { delta: +f.elements.delta.value, note: f.elements.note.value }); toast('Yangi balans: ' + money(r.balance), 'ok'); closeModal(); loadUsers($('#uq') ? $('#uq').value : ''); },
  async broadcast(f) {
    const fd = new FormData(); fd.set('text', f.elements.text.value); fd.set('target', f.elements.target.value); fd.set('template_id', f.elements.template_id ? f.elements.template_id.value : '0');
    const raw = lines(f.elements.buttons_raw.value); fd.set('buttons', JSON.stringify(raw)); if (f.elements.media.files.length) fd.set('media', f.elements.media.files[0]);
    await api('/api/admin/broadcasts', { form: fd }); toast('Reklama yaratildi. Preview yuborib ko\'ring', 'ok'); render();
  },
  async forced(f) { await A('/forced', { chat: f.elements.chat.value, title: f.elements.title.value, bot_id: f.elements.bot_id.value ? +f.elements.bot_id.value : null }); toast("Qo'shildi", 'ok'); render(); },
  async 'forced-edit'(f) { await A('/forced/' + f.dataset.id, { chat: f.elements.chat.value, title: f.elements.title.value, bot_id: f.dataset.bot ? +f.dataset.bot : null }, 'PUT'); closeModal(); render(); },
  async refbonus(f) { await A('/settings', { data: { ref_bonus: f.elements.ref_bonus.value } }); toast('Saqlandi', 'ok'); },
  async tkreply(f) { await A(`/tickets/${f.dataset.id}/reply`, { text: f.elements.text.value }); render(); },
  async admin(f) { await A('/admins', { tg_id: +f.elements.tg_id.value, note: f.elements.note.value, perms: $$('input[name=perm]:checked', f).map(x => x.value) }); toast('Saqlandi', 'ok'); render(); },
  async settings(f) { const data = {}; ['platform_name', 'ref_bonus', 'topup_min', 'guide_text', 'support_text'].forEach(k => data[k] = f.elements[k].value); await A('/settings', { data }); toast('Saqlandi', 'ok'); }
};
document.addEventListener('click', e => {
  const go = e.target.closest('[data-go]'); if (go) { e.preventDefault(); return nav(go.dataset.go); }
  const a = e.target.closest('[data-act]'); if (a && acts[a.dataset.act]) guard(() => acts[a.dataset.act](a), a);
});
document.addEventListener('submit', e => {
  const f = e.target.closest('[data-form]'); if (!f) return;
  e.preventDefault(); guard(() => forms[f.dataset.form](f), f.querySelector('button'));
});
window.addEventListener('hashchange', render);

async function boot() {
  applyTheme('dark');
  try { S.me = await login(); S.adm = await A('/me'); } catch (e) {
    const denied = /ruxsat/i.test(e.message);
    $('#app').innerHTML = `<div class="gate"><div class="card"><div class="logo" style="margin:0 auto 14px;width:56px;height:56px">${ic('shield')}</div><h2>${e.message === 'NOTG' ? 'Telegram orqali oching' : denied ? "Ruxsat yo'q" : 'Kirib bo\'lmadi'}</h2>
    <p class="mut">${e.message === 'NOTG' ? "Admin panel faqat botdagi «🛠 Admin panel» tugmasi orqali ochiladi." : denied ? "Bu bo'lim faqat adminlar uchun." : esc(e.message)}</p></div></div>`;
    return;
  }
  applyTheme(S.me.theme);
  render();
}
boot();
