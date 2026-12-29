const botCard = b => card(`<b>${esc(b.name)}</b> @${esc(b.username)}<div class="mut">${esc(b.template)} · ${esc(b.status)} · ${b.days_left} kun qoldi</div>${b.last_error ? `<div>⚠️ ${esc(b.last_error)}</div>` : ""}` +
  row(...[["start", "▶️"], ["stop", "⏹"], ["restart", "🔄"], ["extend", "Uzaytirish"], ["delete", "🗑"]].map(([a, l]) => btn(l, async () => {
    if ((a === "delete" || a === "extend") && !confirm("Tasdiqlaysizmi?")) return;
    await post(`/bots/${b.id}/${a}`); reload();
  })), btn("Log", async () => show(card(`<pre>${esc((await api(`/bots/${b.id}/logs`)).logs)}</pre>`) + btn("Orqaga", reload)))));

function createForm(t) {
  show(card(`<b>${esc(t.name)}</b><input id="tok" placeholder="BotFather bergan token"><input id="adm" type="number" placeholder="Admin Telegram ID (ixtiyoriy)">` +
    row(btn(`Yaratish (${money(t.your_price)})`, async () => {
      await api("/bots", { template_id: t.id, token: $("#tok").value.trim(), admin_id: +$("#adm").value || null });
      go("Botlarim");
    }), btn("Orqaga", reload))));
}

async function ticket(t) {
  const d = await api("/tickets/" + t);
  show(card(`<b>${esc(d.subject)}</b>` + d.messages.map(m => `<p><b>${m.staff ? "Admin" : "Siz"}:</b> ${esc(m.text)}</p>`).join("")) +
    (d.status === "closed" ? "" : `<textarea id="msg"></textarea>` + btn("Yuborish", async () => { await api(`/tickets/${t}/reply`, { text: $("#msg").value }); await ticket(t); })) + " " + btn("Orqaga", reload));
}

function tick() {
  const el = $("#count"); if (!el) return;
  const now = new Date(), s = Math.floor((new Date(now.getFullYear() + 1, 0, 1) - now) / 1000);
  el.innerHTML = [[s / 86400, "KUN"], [s / 3600 % 24, "SOAT"], [s / 60 % 60, "DAQIQA"], [s % 60, "SONIYA"]].map(([v, l]) => `<span><b>${Math.floor(v)}</b>${l}</span>`).join("");
}
setInterval(tick, 1000);

pages = {
  async "Bosh sahifa"() {
    const d = await api("/dashboard"), f = await api("/forced"), i = await api("/info");
    $("#title").textContent = d.me.platform_name || "Bot Factory";
    $("#bal").hidden = false; $("#bal").textContent = money(d.me.balance); $("#bal").onclick = () => go("Hamyon");
    const tile = (icon, label, value, page) => card(`${icon} <span class="mut">${label}</span><span class="big">${value}</span><div class="row ghost">${btn("Ochish →", () => go(page))}</div>`);
    show(`<div class="card hero"><div class="mut">✨ SHAXSIY KABINET</div><h1>Xush kelibsiz, ${esc(d.me.first_name)}! 👋</h1><div class="mut">Telegram botingizni bir necha daqiqada yarating va boshqaring.</div>` +
      row(btn("➕ Yangi bot yaratish", () => go("Katalog")), btn("💳 Balansni to'ldirish", () => go("Hamyon")), d.me.is_admin ? btn("⚙️ Admin panel", () => location.href = "/admin" + location.search + location.hash) : "") + `</div>` +
      `<div class="card hero">🎄 <b>Yangi yil yaqinlashmoqda!</b><div class="count" id="count"></div></div><div class="grid">` +
      tile("💰", "Joriy balans", money(d.me.balance), "Hamyon") + tile("🤖", "Botlarim", d.bots_total + " ta", "Botlarim") +
      tile("🟢", "Ishlayotgan", d.bots_running + " ta", "Botlarim") + tile("🔔", "Yangi xabarlar", d.me.unread + " ta", "Xabarlar") + `</div>` +
      f.map(c => card(`📢 Kanalga a'zo bo'ling: <a href="${esc(c.url)}" target="_blank">${esc(c.title || c.chat)}</a>`)).join("") + (i.guide ? card(esc(i.guide)) : ""));
    tick();
  },
  async "Katalog"() {
    show(`<div class="grid">` + list(await api("/templates"), t => card((t.image ? `<img src="${t.image}" alt="">` : "") + `<b>${esc(t.name)}</b><p>${esc(t.description)}</p><div class="mut">${t.features.map(esc).join(" · ")}<br>Sinov: ${t.trial_days} kun · Oyiga ${money(t.monthly_price)}</div>` + row(btn("Yaratish", () => createForm(t))))) + `</div>`);
  },
  async "Botlarim"() { show(list(await api("/bots"), botCard)); },
  async "Hamyon"() {
    const w = await api("/wallet"), p = await api("/payments");
    show(`<div class="grid">` + card(`<b>1. Karta rekvizitlari</b><div class="bank">UZCARD / HUMO<b>${esc(w.card.card_number)}</b>${esc(w.card.card_holder)}</div><div class="ghost">${btn("📋 Nusxa olish", () => navigator.clipboard.writeText(w.card.card_number))}</div>`) +
      card(`<b>2. To'lovni tasdiqlash</b><div class="row ghost">${[5000, 10000, 25000, 50000, 100000].map(n => btn(n.toLocaleString("ru-RU"), () => { $("#sum").value = n; })).join("")}</div><input id="sum" type="number" placeholder="Summa (kamida ${w.card.min})"><input id="chk" type="file" accept="image/*">` +
      btn("Chek yuborish", async () => {
        const f = new FormData(), file = $("#chk").files[0];
        if (!file) throw new Error("Chek rasmini tanlang");
        f.append("amount", $("#sum").value); f.append("receipt", file);
        await api("/payments", f); reload();
      })) + `</div>` + list(p, x => card(`${money(x.amount)} · ${esc(x.status)} ${esc(x.reason)}<div class="mut">${date(x.created_at)}</div>`)));
  },
  async "Referal"() {
    const r = await api("/referral");
    show(card(`Havolangiz:<p><b>${esc(r.link)}</b></p>Bonus: ${money(r.bonus)}<br>Jami ishlandi: ${money(r.earned)}`) + list(r.list, x => card(`${esc(x.name)} · ${esc(x.status)}`)));
  },
  async "Xabarlar"() {
    const n = await api("/notifications"); await post("/notifications/read");
    show(list(n, x => card(`<b>${esc(x.title)}</b><p>${esc(x.body)}</p><div class="mut">${date(x.created_at)}</div>`)));
  },
  async "Yordam"() {
    const t = await api("/tickets");
    show(card(`<input id="sub" placeholder="Mavzu"><textarea id="txt" placeholder="Savolingiz"></textarea>` + btn("Yuborish", async () => { await api("/tickets", { subject: $("#sub").value, text: $("#txt").value }); reload(); })) +
      list(t, x => card(`${esc(x.subject)} · ${esc(x.status)}` + row(btn("Ochish", () => ticket(x.id))))));
  }
};
login().then(() => go("Bosh sahifa")).catch(e => show(card(esc(e.message))));
