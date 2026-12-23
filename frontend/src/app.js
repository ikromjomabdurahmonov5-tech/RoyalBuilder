/* Foydalanuvchi Web App */
const S = { me: null, timer: null };
const NAV = [['dashboard', 'Dashboard', 'home'], ['catalog', 'Bot katalogi', 'grid'], ['bots', 'Botlarim', 'bot'], ['wallet', 'Hamyon', 'wallet'],
  ['payments', "To'lovlar", 'card'], ['referral', 'Referal', 'gift'], ['support', 'Support', 'help'], ['notifications', 'Bildirishnomalar', 'bell'],
  ['profile', 'Profil', 'user'], ['settings', 'Sozlamalar', 'settings']];
const BOTTOM = [['dashboard', 'Asosiy', 'home'], ['catalog', 'Katalog', 'grid'], ['bots', 'Botlarim', 'bot'], ['wallet', 'Hamyon', 'wallet'], ['profile', 'Profil', 'user']];
const nav = h => { location.hash = '#/' + h; };
const route = () => { const p = (location.hash.slice(2) || 'dashboard').split('/'); return { page: p[0], id: p[1] }; };

function shell() {
  const m = S.me, r = route().page;
  const item = ([k, t, i]) => `<button class="nav ${r === k ? 'on' : ''}" data-go="${k}">${ic(i)}<span>${t}</span>${k === 'notifications' && m.unread ? `<span class="badge b-bad">${m.unread}</span>` : ''}</button>`;
  $('#app').innerHTML = `<div class="shell">
  <aside class="side"><div class="brand"><div class="logo">${ic('bot')}</div>${esc(m.platform_name)}</div>${NAV.map(item).join('')}
    ${m.is_admin ? `<a class="nav" href="/admin">${ic('shield')}<span>Admin panel</span></a>` : ''}</aside>
  <div class="main"><header class="top"><div class="brand"><div class="logo">${ic('bot')}</div></div><div class="sp"></div>
    <button class="iconbtn" data-go="notifications" title="Bildirishnomalar">${ic('bell')}${m.unread ? `<span class="dot">${m.unread}</span>` : ''}</button>
    <button class="chip bal" id="balance" data-go="wallet">${ic('wallet')}<span>${money(m.balance)}</span></button>
    <div class="avatar" data-go="profile">${esc((m.first_name || 'U')[0].toUpperCase())}</div></header>
  <main class="view" id="view">${spinner}</main></div>
  <nav class="bottom">${BOTTOM.map(([k, t, i]) => `<button class="${r === k ? 'on' : ''}" data-go="${k}">${ic(i)}${t}</button>`).join('')}</nav></div>`;
}
async function refreshMe() { S.me = await api('/api/me'); }
async function render() {
  clearInterval(S.timer);
  const { page, id } = route();
  if (!S.me) return;
  shell();
  const fn = pages[page] || pages.dashboard;
  try { $('#view').innerHTML = await fn(id); } catch (e) { $('#view').innerHTML = empty('x', e.message); }
  if (afters[page]) afters[page](id);
}
const afters = {};
const pages = {};

pages.dashboard = async () => {
  const d = await api('/api/dashboard'); S.me = d.me;
  const ne = d.next_expiry;
  return `<h1>Salom, ${esc(S.me.first_name)} 👋</h1><p class="mut">Botlaringizni bir joydan boshqaring</p><br>
  <div class="grid g4 keep"><div class="card hero stat"><b>${money(d.me.balance)}</b><span class="mut">Balans</span></div>
  <div class="card stat"><b>${d.bots_total}</b><span>Jami botlar</span></div><div class="card stat"><b>${d.bots_running}</b><span>Ishlayotgan</span></div>
  <div class="card stat"><b>${d.bots_trial}</b><span>Sinovdagi</span></div></div><br>
  <div class="grid g2"><div class="card"><h3>Eng yaqin obuna tugashi</h3>${ne ? `<p><b>${esc(ne.name)}</b> ${sbadge(ne.status)}</p><p class="mut">${fdate(ne.until)} · ${ne.days_left} kun qoldi</p><button class="btn sm" data-go="bots">Botlarim</button>` : '<p class="mut">Hali botlar yo\'q</p>'}</div>
  <div class="card"><h3>Tezkor amallar</h3><div class="row"><button class="btn pri" data-go="catalog">${ic('plus')} Bot yaratish</button><button class="btn" data-go="wallet">${ic('card')} Hisob to'ldirish</button></div>
  ${d.me.free_bot_available ? '<p class="mut sm">🎁 Birinchi botingiz bepul!</p>' : ''}</div></div><br>
  <div class="card"><h3>So'nggi bildirishnomalar</h3>${d.notifications.length ? `<div class="list">${d.notifications.map(n => `<div><b>${esc(n.title)}</b><div class="mut sm">${esc(n.body)}</div></div>`).join('')}</div>` : '<p class="mut">Yangiliklar yo\'q</p>'}</div>`;
};

const tplCard = t => `<div class="card hover" data-go="template/${t.id}" style="cursor:pointer"><div class="thumb">${t.image ? `<img src="${t.image}" alt="">` : ic('bot')}</div>
  <h3>${esc(t.name)}</h3><p class="mut sm">${esc((t.description || '').slice(0, 90))}</p><div class="row between" style="margin-top:10px">
  <span class="price">${t.your_price === 0 ? '<span class="badge b-ok">Bepul</span>' : money(t.your_price)}</span><span class="mut sm">${money(t.monthly_price)}/oy</span></div></div>`;
pages.catalog = async () => {
  const t = await api('/api/templates');
  return `<h1>Bot katalogi</h1><p class="mut">Shablonni tanlang va o'z botingizni ishga tushiring</p><br>${t.length ? `<div class="grid gauto">${t.map(tplCard).join('')}</div>` : empty('box', "Hozircha shablonlar yo'q")}`;
};
pages.template = async id => {
  const t = await api('/api/templates/' + id);
  return `<button class="btn sm" data-go="catalog">${ic('back')} Orqaga</button><br><br><div class="grid g2"><div class="card"><div class="thumb" style="height:220px">${t.image ? `<img src="${t.image}" alt="">` : ic('bot')}</div></div>
  <div class="card"><h1>${esc(t.name)}</h1><p>${esc(t.description)}</p><h3>Funksiyalari</h3><div class="col sm">${(t.features || []).map(f => `<div>${ic('check')} ${esc(f)}</div>`).join('') || '—'}</div><br>
  <div class="grid g3 keep" style="grid-template-columns:repeat(3,1fr)"><div class="card stat"><b>${t.your_price === 0 ? 'Bepul' : money(t.your_price)}</b><span>Yaratish</span></div><div class="card stat"><b>${t.trial_days} kun</b><span>Sinov</span></div><div class="card stat"><b>${money(t.monthly_price)}</b><span>Oylik</span></div></div>
  <br><button class="btn pri block" data-go="create/${t.id}">${ic('plus')} Bot yaratish</button></div></div>`;
};
pages.create = async id => {
  const t = await api('/api/templates/' + id);
  const low = t.your_price > S.me.balance;
  return `<button class="btn sm" data-go="template/${t.id}">${ic('back')} Orqaga</button><br><br><div class="card" style="max-width:640px"><div class="steps"><span class="on"></span><span class="on"></span><span id="st3"></span></div><br>
  <h2>${esc(t.name)} yaratish</h2><p class="mut">1) @BotFather da /newbot buyrug'i bilan bot yarating. 2) Bergan <b>tokenni</b> pastga kiriting.</p>
  ${low ? `<p class="neg">Balans yetarli emas (kerak: ${money(t.your_price)}).</p><button class="btn pri" data-go="wallet">Hisobni to'ldirish</button>` : `<form data-form="create" data-id="${t.id}"><label>Admin Telegram ID</label>
  <input name="admin_id" required inputmode="numeric" pattern="[0-9]{5,15}" value="${S.me.tg_id}">
  <label>BotFather tokeni</label>
  <input name="token" required autocomplete="off" placeholder="123456789:AAH..."><p class="sm mut">Yaratish: ${t.your_price === 0 ? 'bepul' : money(t.your_price)} · sinov ${t.trial_days} kun</p>
  <button class="btn pri block" id="mk-btn">${ic('play')} Yaratish va ishga tushirish</button></form><div id="mk-status"></div>`}</div>`;
};
pages.bots = async () => {
  const b = await api('/api/bots');
  if (!b.length) return `<h1>Botlarim</h1>${empty('bot', "Hali botlar yo'q")}<div style="text-align:center"><button class="btn pri" data-go="catalog">${ic('plus')} Birinchi botni yaratish</button></div>`;
  return `<div class="row between"><h1>Botlarim</h1><button class="btn pri sm" data-go="catalog">${ic('plus')} Yangi bot</button></div><div class="grid gauto">${b.map(x => `<div class="card col">
  <div class="row between"><b>${esc(x.name)}</b>${sbadge(x.status)}</div><div class="mut sm">@${esc(x.username)} · ${esc(x.template)}</div>
  <div class="sm">Sinov: ${fdate(x.trial_until)}<br>Obuna: ${fdate(x.paid_until)}<br>Qolgan: <b>${x.days_left} kun</b></div>${x.last_error ? `<div class="neg sm">${esc(x.last_error)}</div>` : ''}
  <div class="row">${['running', 'starting'].includes(x.status) ? `<button class="btn sm" data-act="stop" data-id="${x.id}">${ic('stop')} To'xtatish</button>` : `<button class="btn sm" data-act="start" data-id="${x.id}">${ic('play')} Ishga tushirish</button>`}
  <button class="btn sm" data-act="restart" data-id="${x.id}">${ic('refresh')}</button><button class="btn sm" data-act="logs" data-id="${x.id}">${ic('file')}</button><button class="btn sm bad" data-act="del" data-id="${x.id}">${ic('trash')}</button></div>
  <button class="btn pri sm" data-act="extend" data-id="${x.id}" data-price="${x.monthly_price}">${ic('card')} Obunani uzaytirish (${money(x.monthly_price)})</button></div>`).join('')}</div>`;
};
afters.bots = () => { S.timer = setInterval(async () => { try { const b = await api('/api/bots'); if (b.some(x => x.status === 'starting') && route().page === 'bots') render(); else clearInterval(S.timer); } catch (e) {} }, 3000); };

pages.wallet = async () => {
  const w = await api('/api/wallet'); S.me.balance = w.balance;
  const c = w.card;
  return `<h1>Hamyon</h1><div class="grid g2"><div class="card hero stat"><span class="mut">Joriy balans</span><b style="font-size:34px">${money(w.balance)}</b></div>
  <div class="card"><h3>Hisobni to'ldirish</h3>${c.card_number ? `<p class="mut sm">Shu kartaga o'tkazing:</p><div class="copy" data-copy="${esc(c.card_number)}">${esc(c.card_number)}</div><p class="sm">${esc(c.card_holder)}</p>
  <form data-form="topup"><label>Summa (kamida ${money(c.min)})</label><input name="amount" type="number" min="${c.min}" required><label>Chek rasmi</label><input name="receipt" type="file" accept="image/*" required><br><button class="btn pri block">${ic('upload')} Chekni yuborish</button></form>` : '<p class="mut">To\'lov kartasi hali sozlanmagan</p>'}</div></div><br>
  <div class="card"><h3>Operatsiyalar tarixi</h3>${w.transactions.length ? `<div class="list">${w.transactions.map(t => `<div class="row between"><div><b>${esc(t.note || t.kind)}</b><div class="mut sm">${fdate(t.created_at)}</div></div><span class="${t.delta > 0 ? 'pos' : 'neg'}">${t.delta > 0 ? '+' : ''}${money(t.delta)}</span></div>`).join('')}</div>` : '<p class="mut">Hali operatsiyalar yo\'q</p>'}</div>`;
};
pages.payments = async () => {
  const p = await api('/api/payments');
  return `<h1>To'lovlar</h1><div class="card">${p.length ? `<div class="list">${p.map(x => `<div class="row between"><div><b>${money(x.amount)}</b> ${pbadge(x.status)}<div class="mut sm">${fdate(x.created_at)}${x.reason ? ' · ' + esc(x.reason) : ''}</div></div><button class="btn sm" data-act="receipt" data-id="${x.id}">${ic('eye')} Chek</button></div>`).join('')}</div>` : empty('card', "To'lovlar yo'q")}</div>`;
};
pages.referral = async () => {
  const r = await api('/api/referral');
  return `<h1>Referal dasturi</h1><div class="grid g3 keep"><div class="card stat"><b>${money(r.bonus)}</b><span>Har bir do'st uchun</span></div><div class="card stat"><b>${r.list.length}</b><span>Takliflar</span></div><div class="card stat"><b>${money(r.earned)}</b><span>Ishlangan</span></div></div><br>
  <div class="card"><p class="mut">Do'stingiz havolangiz orqali kirib, birinchi botini yaratsa, bonus olasiz.</p><div class="copy" data-copy="${esc(r.link)}">${esc(r.link)}</div><br>
  <div class="row"><button class="btn pri" data-copy="${esc(r.link)}">${ic('copy')} Nusxalash</button><button class="btn" data-act="share" data-link="${esc(r.link)}">${ic('send')} Ulashish</button></div></div><br>
  <div class="card"><h3>Takliflar</h3>${r.list.length ? `<div class="list">${r.list.map(x => `<div class="row between"><span>${esc(x.name)}</span><span>${x.status === 'paid' ? `<span class="badge b-ok">+${money(x.bonus)}</span>` : '<span class="badge b-warn">Kutilmoqda</span>'}</span></div>`).join('')}</div>` : '<p class="mut">Hali takliflar yo\'q</p>'}</div>`;
};
pages.notifications = async () => {
  const n = await api('/api/notifications');
  api('/api/notifications/read', { method: 'POST', json: {} }).then(() => { S.me.unread = 0; }).catch(() => {});
  return `<h1>Bildirishnomalar</h1><div class="card">${n.length ? `<div class="list">${n.map(x => `<div><div class="row between"><b>${x.seen ? '' : '🔵 '}${esc(x.title)}</b><span class="mut sm">${fdate(x.created_at)}</span></div><div class="mut sm">${esc(x.body)}</div></div>`).join('')}</div>` : empty('bell', "Bildirishnomalar yo'q")}</div>`;
};
pages.support = async id => {
  if (id) {
    const t = await api('/api/tickets/' + id);
    return `<button class="btn sm" data-go="support">${ic('back')} Orqaga</button><br><br><div class="card"><div class="row between"><h2>#${t.id} ${esc(t.subject)}</h2><span class="badge">${esc(t.status)}</span></div>
    <div class="col">${t.messages.map(m => `<div class="msg ${m.staff ? 'staff' : ''}">${esc(m.text)}<div class="mut sm">${m.staff ? 'Support' : 'Siz'} · ${fdate(m.created_at)}</div></div>`).join('')}</div>
    ${t.status !== 'closed' ? `<form data-form="reply" data-id="${t.id}"><label>Javob</label><textarea name="text" required></textarea><br><button class="btn pri">${ic('send')} Yuborish</button></form>` : '<p class="mut">Murojaat yopilgan</p>'}</div>`;
  }
  const [t, info] = await Promise.all([api('/api/tickets'), api('/api/info')]);
  return `<h1>Support</h1><p class="mut">${esc(info.support)}</p><div class="grid g2"><div class="card"><h3>Yangi murojaat</h3><form data-form="ticket"><label>Mavzu</label><input name="subject" required minlength="3"><label>Xabar</label><textarea name="text" required minlength="3"></textarea><br><button class="btn pri">${ic('send')} Yuborish</button></form></div>
  <div class="card"><h3>Murojaatlarim</h3>${t.length ? `<div class="list">${t.map(x => `<div class="row between" data-go="support/${x.id}" style="cursor:pointer"><span>#${x.id} ${esc(x.subject)}</span><span class="badge">${esc(x.status)}</span></div>`).join('')}</div>` : '<p class="mut">Murojaatlar yo\'q</p>'}</div></div><br>
  <div class="card"><h3>📚 Qo'llanma</h3><p style="white-space:pre-wrap">${esc(info.guide)}</p></div>`;
};
pages.profile = async () => {
  const m = S.me;
  return `<h1>Profil</h1><div class="card row"><div class="avatar" style="width:64px;height:64px;font-size:26px">${esc((m.first_name || 'U')[0].toUpperCase())}</div><div><h2 style="margin:0">${esc(m.first_name)}</h2><div class="mut">@${esc(m.username || '—')} · ID ${m.tg_id}</div><div class="mut sm">Ro'yxatdan o'tgan: ${fday(m.created_at)}</div></div></div><br>
  <div class="grid g2 keep"><div class="card stat"><b>${money(m.balance)}</b><span>Balans</span></div><div class="card stat"><b>${esc(m.ref_code)}</b><span>Referal kod</span></div></div><br>
  <div class="card col">${NAV.filter(n => !['dashboard', 'catalog', 'bots', 'wallet', 'profile'].includes(n[0])).map(([k, t, i]) => `<button class="nav" data-go="${k}">${ic(i)}${t}</button>`).join('')}${m.is_admin ? `<a class="nav" href="/admin">${ic('shield')} Admin panel</a>` : ''}</div>`;
};
pages.settings = async () => {
  const m = S.me;
  return `<h1>Sozlamalar</h1><div class="card"><h3>Mavzu</h3><div class="row">${[['dark', 'Qorong\'u', 'moon'], ['light', 'Yorug\'', 'sun'], ['system', 'Tizim', 'settings']].map(([k, t, i]) => `<button class="btn ${m.theme === k ? 'pri' : ''}" data-act="theme" data-id="${k}">${ic(i)} ${t}</button>`).join('')}</div></div><br>
  <div class="card"><h3>Ilova haqida</h3><p class="mut">${esc(m.platform_name)} · Telegram bot yaratish platformasi</p></div>`;
};

/* ---------- hodisalar ---------- */
const acts = {
  async stop(el) { await botAct(el.dataset.id, 'stop'); },
  async start(el) { await botAct(el.dataset.id, 'start'); },
  async restart(el) { await botAct(el.dataset.id, 'restart'); },
  async extend(el) { if (await ask(`Obuna 30 kunga uzaytiriladi: ${money(el.dataset.price)}. Davom etamizmi?`)) { await botAct(el.dataset.id, 'extend'); await refreshMe(); } },
  async del(el) { if (await ask("Botni butunlay o'chirishni tasdiqlaysizmi?", "Ha, o'chirish")) { await botAct(el.dataset.id, 'delete'); } },
  async logs(el) { const d = await api(`/api/bots/${el.dataset.id}/logs`); modal(`<h3>Loglar</h3><pre class="log">${esc(d.logs)}</pre>`, true); },
  receipt(el) { return blobModal(`/api/payments/${el.dataset.id}/receipt`, 'Chek'); },
  async theme(el) { const d = await api('/api/me/theme', { json: { theme: el.dataset.id } }); S.me.theme = d.theme; applyTheme(d.theme); render(); },
  share(el) { const u = 'https://t.me/share/url?url=' + encodeURIComponent(el.dataset.link) + '&text=' + encodeURIComponent('Telegram botingizni o\'zingiz yarating!'); tg ? tg.openTelegramLink(u) : window.open(u, '_blank'); }
};
async function botAct(id, a) { await api(`/api/bots/${id}/${a}`, { method: 'POST', json: {} }); toast('Bajarildi', 'ok'); await refreshMe(); render(); }
const forms = {
  async create(f) {
    const btn = $('#mk-btn'); btn.disabled = true;
    const b = await api('/api/bots', { json: { template_id: +f.dataset.id, token: f.elements.token.value.trim(), admin_id: +f.elements.admin_id.value } });
    $('#st3').classList.add('on'); $('#mk-status').innerHTML = `<br><div class="bar"><i style="width:60%"></i></div><p class="mut">@${esc(b.username)} ishga tushirilmoqda…</p>`;
    for (let i = 0; i < 40; i++) {
      await new Promise(r => setTimeout(r, 2000));
      const cur = (await api('/api/bots')).find(x => x.id === b.id);
      if (!cur) { toast("Bot ishga tushmadi. Bildirishnomalarni ko'ring", 'err'); await refreshMe(); return nav('notifications'); }
      if (cur.status !== 'starting') { toast(cur.status === 'running' ? 'Bot ishga tushdi ✅' : 'Holat: ' + cur.status, 'ok'); await refreshMe(); return nav('bots'); }
    }
    nav('bots');
  },
  async topup(f) { await api('/api/payments', { form: fileToForm(f) }); toast("Chek yuborildi. Admin tasdiqlashini kuting", 'ok'); nav('payments'); },
  async ticket(f) { const t = await api('/api/tickets', { json: { subject: f.elements.subject.value, text: f.elements.text.value } }); nav('support/' + t.id); },
  async reply(f) { await api(`/api/tickets/${f.dataset.id}/reply`, { json: { text: f.elements.text.value } }); render(); }
};
document.addEventListener('click', e => {
  const go = e.target.closest('[data-go]'); if (go) { e.preventDefault(); return nav(go.dataset.go); }
  const cp = e.target.closest('[data-copy]'); if (cp) return copyText(cp.dataset.copy);
  const a = e.target.closest('[data-act]'); if (a && acts[a.dataset.act]) guard(() => acts[a.dataset.act](a), a);
});
document.addEventListener('submit', e => {
  const f = e.target.closest('[data-form]'); if (!f) return;
  e.preventDefault(); guard(() => forms[f.dataset.form](f), f.querySelector('button'));
});
window.addEventListener('hashchange', render);

async function boot() {
  applyTheme('dark');
  try {
    await login(); await refreshMe();
  } catch (e) {
    $('#app').innerHTML = `<div class="gate"><div class="card"><div class="logo" style="margin:0 auto 14px;width:56px;height:56px">${ic('bot')}</div><h2>${e.message === 'NOTG' ? 'Telegram orqali oching' : 'Kirib bo\'lmadi'}</h2>
    <p class="mut">${e.message === 'NOTG' ? "Bu ilova faqat Telegram botidagi «🌐 Web App» tugmasi orqali ochiladi." : esc(e.message)}</p></div></div>`;
    return;
  }
  applyTheme(S.me.theme);
  if (tg) { try { tg.BackButton.onClick(() => history.back()); } catch (e) {} }
  render();
}
boot();
