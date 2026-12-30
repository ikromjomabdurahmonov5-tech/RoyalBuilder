const tg = window.Telegram?.WebApp; tg?.ready(); tg?.expand();
let token = "";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
const money = v => Number(v || 0).toLocaleString("ru-RU") + " so'm";
const date = v => v ? new Date(/Z|[+-]\d\d:\d\d$/.test(v) ? v : v + "Z").toLocaleString("ru-RU") : "-";

async function raw(path, body, method) {
  const form = body instanceof FormData;
  const r = await fetch("/api" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: { Authorization: "Bearer " + token, ...(body && !form ? { "Content-Type": "application/json" } : {}) },
    body: body && !form ? JSON.stringify(body) : body
  });
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail;
    throw new Error(typeof d === "string" ? d : "Xatolik (" + r.status + "). Maydonlarni tekshiring");
  }
  return r;
}
const api = async (p, b, m) => (await raw(p, b, m)).json();
const post = p => api(p, null, "POST");

// Tugmalar: har biriga funksiya biriktiriladi
let actions = [];
const btn = (label, fn) => `<button data-a="${actions.push(fn) - 1}">${label}</button>`;
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-a]");
  if (!b) return;
  b.disabled = true;
  try { await actions[b.dataset.a](); } catch (x) { alert(x.message); }
  b.disabled = false;
});
const card = html => `<div class="card">${html}</div>`;
const row = (...x) => `<div class="row">${x.join("")}</div>`;
const list = (items, fn) => items.length ? items.map(fn).join("") : card("Hozircha bo'sh");
const show = html => { $("#main").innerHTML = html; };

// Qor, mavzu va qor tugmasi
const root = document.documentElement.classList;
const save = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
try { if (localStorage.light === "1") root.add("light"); if (localStorage.nosnow === "1") root.add("nosnow"); } catch {}
$("#theme").onclick = () => save("light", +root.toggle("light"));
$("#snow").onclick = () => save("nosnow", +root.toggle("nosnow"));
for (let i = 0; i < 45; i++) {
  const f = document.createElement("i"), r = Math.random;
  f.className = "flake"; f.textContent = i % 6 ? "•" : "❄";
  f.style.cssText = `left:${r() * 100}vw;font-size:${8 + r() * 12}px;animation-duration:${8 + r() * 10}s;animation-delay:-${r() * 18}s`;
  document.body.append(f);
}
const icons = { "Bosh sahifa": "🏠", "Katalog": "🤖", "Botlarim": "📋", "Hamyon": "💳", "Referal": "🎁", "Xabarlar": "🔔", "Yordam": "🎧", "Statistika": "📊", "Shablonlar": "🧩", "Userlar": "👥", "Botlar": "🤖", "To'lovlar": "💳", "Reklama": "📣", "Majburiy obuna": "📢", "Murojaatlar": "🎧", "Sozlamalar": "⚙️", "Adminlar": "🛡" };

const STATUS = { running: "🟢 Ishlayapti", stopped: "⏸ To'xtatilgan", starting: "🟡 Ishga tushmoqda", expired: "⌛ Muddati tugagan", error: "🔴 Xato" };
const badge = s => `<span class="badge ${esc(s)}">${STATUS[s] || esc(s)}</span>`;
const avatar = (b, base = "") => `<span class="ava" data-ava="${base}/bots/${b.id}/avatar">${esc((b.name || "?")[0].toUpperCase())}</span>`;
const avaCache = {};
new MutationObserver(() => document.querySelectorAll("[data-ava]").forEach(async el => {
  const u = el.dataset.ava; el.removeAttribute("data-ava");
  avaCache[u] ||= raw(u).then(r => r.blob()).then(x => URL.createObjectURL(x)).catch(() => "");
  const src = await avaCache[u];
  if (src) el.innerHTML = `<img src="${src}" alt="">`;
})).observe($("#main"), { childList: true, subtree: true });

let pages = {}, current = "";
async function go(name) {
  current = name; actions = [];
  $("#nav").innerHTML = Object.keys(pages).map(n => `<button class="${n === name ? "on" : ""}" data-a="${actions.push(() => go(n)) - 1}">${icons[n] || ""} ${n}</button>`).join("");
  show("Yuklanmoqda…");
  try { await pages[name](); } catch (x) { show(card(esc(x.message))); }
}
const reload = () => go(current);

async function login() {
  const dev = new URLSearchParams(location.search).get("dev");
  // initData: Telegram skriptidan, bo'lmasa to'g'ridan-to'g'ri manzildagi #tgWebAppData dan
  const init = tg?.initData || new URLSearchParams(location.hash.slice(1)).get("tgWebAppData") || "";
  if (init || dev) {
    const d = await api(init ? "/auth/telegram" : "/auth/dev", init ? { init_data: init } : { tg_id: +dev });
    token = d.token;
    try { sessionStorage.token = token; } catch {}
    return d.user;
  }
  // Asosiy sahifadan /admin ga o'tganda saqlangan sessiya ishlatiladi
  try { token = sessionStorage.token || ""; } catch {}
  if (token) return api("/me");
  throw new Error("Bu sahifani Telegram bot ichidagi Web App tugmasi orqali oching. (platforma: " + (tg?.platform || "skript yuklanmadi") + ")");
}
