const A = "/admin";
const field = (id, label, value = "", type = "text") => `<label class="mut">${label}<input id="${id}" type="${type}" value="${esc(value)}"></label>`;
const val = id => $("#" + id).value;
const act = (label, path, ask, method = "POST") => btn(label, async () => {
  if (ask && !confirm(ask)) return;
  await api(A + path, null, method); reload();
});

function tplForm(t = {}) {
  show(card(field("name", "Nomi", t.name) + field("description", "Tavsif", t.description) + field("features", "Imkoniyatlar (vergul bilan)", (t.features || []).join(", ")) +
    field("create_price", "Yaratish narxi", t.create_price ?? 18000, "number") + field("trial_days", "Sinov kunlari", t.trial_days ?? 3, "number") + field("monthly_price", "Oylik narx", t.monthly_price ?? 10000, "number") +
    [["main_py", "main.py"], ["requirements", "requirements.txt"], ["env_file", ".env"], ["web_py", "web.py"], ["image", "Rasm"]].map(([i, l]) => field(i, l, "", "file")).join("") +
    row(btn("Saqlash", async () => {
      const f = new FormData();
      ["name", "description", "features", "create_price", "trial_days", "monthly_price"].forEach(k => f.append(k, val(k)));
      f.append("hidden", !!t.hidden);
      ["main_py", "requirements", "env_file", "web_py", "image"].forEach(k => { const x = $("#" + k).files[0]; if (x) f.append(k, x); });
      await api(A + "/templates" + (t.id ? "/" + t.id : ""), f); reload();
    }), btn("Orqaga", reload))));
}

async function receipt(id) {
  const url = URL.createObjectURL(await (await raw(`${A}/payments/${id}/receipt`)).blob());
  show(card(`<img src="${url}" alt="Chek">`) + btn("Orqaga", reload));
}

async function users(q = "") {
  const u = await api(A + "/users?q=" + encodeURIComponent(q));
  show(`<input id="q" placeholder="Ism, username yoki ID" value="${esc(q)}">` + btn("Qidirish", () => users(val("q"))) +
    list(u, x => card(`<b>${esc(x.first_name)}</b> @${esc(x.username)} (${x.tg_id})<br>${money(x.balance)} · botlar: ${x.bots}` + row(
      btn("Balans ±", async () => { const d = parseInt(prompt("Summa (ayirish uchun minus bilan)"), 10); if (d) { await api(`${A}/users/${x.id}/balance`, { delta: d }); await users(q); } }),
      btn(x.blocked ? "Blokdan chiqarish" : "Bloklash", async () => { await api(`${A}/users/${x.id}/block`, { blocked: !x.blocked }); await users(q); })))));
}

async function ticket(id) {
  const d = await api(`${A}/tickets/${id}`);
  show(card(`<b>${esc(d.subject)}</b> · ${esc(d.user)}` + d.messages.map(m => `<p><b>${m.staff ? "Admin" : "User"}:</b> ${esc(m.text)}</p>`).join("")) + `<textarea id="msg"></textarea>` +
    row(btn("Javob berish", async () => { await api(`${A}/tickets/${id}/reply`, { text: val("msg") }); await ticket(id); }), act("Yopish", `/tickets/${id}/close`), btn("Orqaga", reload)));
}

const all = {
  stats: ["Statistika", async () => {
    const s = await api(A + "/stats"), c = await api(A + "/chart");
    const tile = (icon, label, v, sub = "") => card(`<span class="ico">${icon}</span><div class="mut">${label}</div><span class="big">${v}</span><div class="mut">${sub}</div>`);
    const chart = (title, key, fmt = x => x) => {
      const max = Math.max(1, ...c.map(d => d[key]));
      return card(`<b>${title}</b> <span class="mut">7 kun · jami ${fmt(c.reduce((n, d) => n + d[key], 0))}</span><div class="bars">` +
        c.map(d => `<div title="${fmt(d[key])}"><small>${d[key] > 9999 ? Math.round(d[key] / 1000) + "k" : d[key]}</small><i style="height:${d[key] / max * 100}px"></i><small>${d.day}</small></div>`).join("") + `</div>`);
    };
    show(`<div class="grid tiles">` + tile("👥", "Foydalanuvchilar", s.users_total, `bugun +${s.users_today} · faol ${s.users_active}`) + tile("🤖", "Botlar", s.bots_total, `sinovda ${s.bots_trial}`) +
      tile("🟢", "Ishlayotgan", s.bots_running, `to'xtagan ${s.bots_stopped}`) + tile("💰", "Jami daromad", money(s.income_total), `bugun ${money(s.income_today)}`) +
      tile("⏳", "Kutilayotgan to'lovlar", s.payments_pending) + tile("🎧", "Ochiq murojaatlar", s.tickets_open) + `</div><div class="grid">` +
      chart("👥 Yangi userlar", "users") + chart("🤖 Yangi botlar", "bots") + chart("💰 Daromad", "income", money) + `</div>`);
  }],
  templates: ["Shablonlar", async () => show(btn("➕ Yangi shablon", () => tplForm()) + list(await api(A + "/templates"), t => card(`<b>${esc(t.name)}</b> ${t.hidden ? "(yashirin)" : ""}<div class="mut">botlar: ${t.bots} · main.py: ${t.has_main ? "bor" : "yo'q"}</div>` +
    row(btn("Tahrirlash", () => tplForm(t)), act(t.hidden ? "Ko'rsatish" : "Yashirish", `/templates/${t.id}/toggle`), act("O'chirish", `/templates/${t.id}`, "O'chirilsinmi?", "DELETE")))))],
  users: ["Userlar", () => users()],
  bots: ["Botlar", async () => show(`<div class="grid">` + list(await api(A + "/bots"), b => card(`<div class="who">${avatar(b, A)}<div class="grow"><b>${esc(b.name || b.username)}</b><div class="mut">@${esc(b.username)}</div></div></div>${badge(b.status)}<div class="mut">Egasi: ${esc(b.owner.name)} · ${b.days_left} kun</div>` +
    row(act("▶️", `/bots/${b.id}/start`), act("⏹", `/bots/${b.id}/stop`), act("🔄", `/bots/${b.id}/restart`), act("+30 kun", `/bots/${b.id}/extend`, "30 kun qo'shilsinmi?")))) + `</div>`)],
  payments: ["To'lovlar", async () => {
    const c = await api(A + "/card"), p = await api(A + "/payments");
    show(card(field("cn", "Karta raqami", c.card_number) + field("ch", "Karta egasi", c.card_holder) + field("min", "Minimal summa", c.min, "number") +
      btn("Saqlash", async () => { await api(A + "/card", { data: { card_number: val("cn"), card_holder: val("ch"), min: val("min") } }); reload(); })) +
      list(p, x => card(`<b>${money(x.amount)}</b> · ${esc(x.user.name)} (${x.user.tg_id})` + row(btn("Chek", () => receipt(x.id)), act("✅ Tasdiqlash", `/payments/${x.id}/approve`, "Tasdiqlansinmi?"),
        btn("❌ Rad etish", async () => { const r = prompt("Sabab"); if (r !== null) { await api(`${A}/payments/${x.id}/reject`, { reason: r }); reload(); } })))));
  }],
  broadcast: ["Reklama", async () => show(card(`<select id="target"><option value="bots">Yaratilgan BARCHA botlar foydalanuvchilariga</option><option value="all">Faqat asosiy bot foydalanuvchilariga</option></select><textarea id="text" placeholder="Reklama matni"></textarea><input id="media" type="file" accept="image/*,video/mp4">` +
    btn("Qoralama yaratish", async () => { const f = new FormData(), m = $("#media").files[0]; f.append("text", val("text")); f.append("target", val("target")); if (m) f.append("media", m); await api(A + "/broadcasts", f); reload(); })) +
    list(await api(A + "/broadcasts"), b => card(`${esc(b.text)}<div class="mut">${esc(b.status)} · ${b.sent}/${b.total}</div>` + row(act("Sinov", `/broadcasts/${b.id}/preview`), act("Yuborish", `/broadcasts/${b.id}/start`, "Hammaga yuborilsinmi?"), act("To'xtatish", `/broadcasts/${b.id}/stop`)))))],
  forced: ["Majburiy obuna", async () => show(card(`<b>Kanal barcha botlarga birdaniga qo'shiladi.</b><div class="mut">Avval asosiy botni kanalga admin qiling.</div>` + field("chat", "Kanal (@username)") + field("ttl", "Nomi") + btn("Qo'shish", async () => { await api(A + "/forced", { chat: val("chat"), title: val("ttl") }); reload(); })) +
    list(await api(A + "/forced"), c => card(`${esc(c.title)} ${esc(c.chat)}` + row(act("O'chirish", `/forced/${c.id}`, "O'chirilsinmi?", "DELETE")))))],
  support: ["Murojaatlar", async () => show(list(await api(A + "/tickets"), t => card(`${esc(t.subject)} · ${esc(t.user)}` + row(btn("Ochish", () => ticket(t.id))))))],
  settings: ["Sozlamalar", async () => {
    const s = await api(A + "/settings"), keys = Object.keys(s);
    show(card(keys.map(k => field(k, k, s[k])).join("") + btn("Saqlash", async () => { await api(A + "/settings", { data: Object.fromEntries(keys.map(k => [k, val(k)])) }); reload(); })));
  }],
  admins: ["Adminlar", async () => {
    const d = await api(A + "/admins");
    show(card(field("aid", "Telegram ID", "", "number") + d.perms.map(p => `<label><input type="checkbox" value="${p}"> ${p}</label> `).join("") +
      row(btn("Qo'shish", async () => { await api(A + "/admins", { tg_id: +val("aid"), perms: [...document.querySelectorAll(":checked")].map(x => x.value) }); reload(); }))) +
      list(d.list, a => card(`${a.tg_id} · ${esc(a.perms.join(", "))}` + (a.super ? "" : row(act("O'chirish", `/admins/${a.tg_id}`, "O'chirilsinmi?", "DELETE"))))));
  }]
};
document.body.classList.add("admin", "nosnow");
login().then(async () => {
  const me = await api(A + "/me");
  // Super adminda barcha bo'limlar, boshqalarda faqat ruxsat berilganlari
  pages = Object.fromEntries(Object.entries(all).filter(([k]) => me.is_super || me.perms.includes(k)).map(([, v]) => v));
  go(Object.keys(pages)[0]);
}).catch(e => show(card(esc(e.message))));
