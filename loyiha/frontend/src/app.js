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

pages = {
  async "Bosh sahifa"() {
    const d = await api("/dashboard"), f = await api("/forced"), i = await api("/info");
    show(card(`Salom, <b>${esc(d.me.first_name)}</b><p>Balans: <b>${money(d.me.balance)}</b></p>Botlar: ${d.bots_total}, ishlayapti: ${d.bots_running}` +
      (d.me.is_admin ? row(btn("Admin panel", () => location.href = "/admin" + location.search + location.hash)) : "")) +
      f.map(c => card(`Kanalga a'zo bo'ling: <a href="${esc(c.url)}" target="_blank">${esc(c.title || c.chat)}</a>`)).join("") +
      (i.guide ? card(esc(i.guide)) : ""));
  },
  async "Katalog"() {
    show(list(await api("/templates"), t => card((t.image ? `<img src="${t.image}" alt="">` : "") + `<b>${esc(t.name)}</b><p>${esc(t.description)}</p><div class="mut">${t.features.map(esc).join(" · ")}<br>Sinov: ${t.trial_days} kun · Oyiga ${money(t.monthly_price)}</div>` + row(btn("Yaratish", () => createForm(t))))));
  },
  async "Botlarim"() { show(list(await api("/bots"), botCard)); },
  async "Hamyon"() {
    const w = await api("/wallet"), p = await api("/payments");
    show(card(`Balans: <b>${money(w.balance)}</b><p>Karta: <b>${esc(w.card.card_number)}</b><br>${esc(w.card.card_holder)}</p><input id="sum" type="number" placeholder="Summa (kamida ${w.card.min})"><input id="chk" type="file" accept="image/*">` +
      btn("Chek yuborish", async () => {
        const f = new FormData(), file = $("#chk").files[0];
        if (!file) throw new Error("Chek rasmini tanlang");
        f.append("amount", $("#sum").value); f.append("receipt", file);
        await api("/payments", f); reload();
      })) + list(p, x => card(`${money(x.amount)} · ${esc(x.status)} ${esc(x.reason)}<div class="mut">${date(x.created_at)}</div>`)));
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
