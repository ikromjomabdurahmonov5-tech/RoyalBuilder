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

let pages = {}, current = "";
async function go(name) {
  current = name; actions = [];
  $("#nav").innerHTML = Object.keys(pages).map(n => `<button class="${n === name ? "on" : ""}" data-a="${actions.push(() => go(n)) - 1}">${n}</button>`).join("");
  show("Yuklanmoqda…");
  try { await pages[name](); } catch (x) { show(card(esc(x.message))); }
}
const reload = () => go(current);

async function login() {
  const dev = new URLSearchParams(location.search).get("dev");
  if (!tg?.initData && !dev) throw new Error("Bu sahifani Telegram bot ichidagi Web App tugmasi orqali oching.");
  const d = await api(tg?.initData ? "/auth/telegram" : "/auth/dev", tg?.initData ? { init_data: tg.initData } : { tg_id: +dev });
  token = d.token; return d.user;
}
