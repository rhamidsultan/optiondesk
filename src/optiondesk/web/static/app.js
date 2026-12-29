"use strict";
// Passkey sign-in (PBI B-19), the day picker (F-19, B-15) and the straddle chart (F-20).
// Binary fields travel as base64url text.
const page = document.body.dataset.page;
const message = document.getElementById("message");
const say = (text, waiting = false) => { message.textContent = text; message.classList.toggle("wait", waiting); };
const toBytes = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const toText = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

async function post(path, body) {
  let r;
  try {
    r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      signal: AbortSignal.timeout(15000) });
  } catch {
    throw new Error("The server did not answer. Check your connection and try again.");
  }
  if (r.status === 401) { location.replace("/signin#ended"); throw new Error("Sign in again."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "The server could not do that. Try again.");
  return data;
}

function plain(credential) {
  const response = {};
  for (const k of ["clientDataJSON", "attestationObject", "authenticatorData", "signature", "userHandle"]) {
    if (credential.response[k]) response[k] = toText(credential.response[k]);
  }
  return { id: credential.id, rawId: toText(credential.rawId), type: credential.type, response };
}

async function signIn() {
  const { token, options } = await post("/api/auth/sign-in/options", {});
  options.challenge = toBytes(options.challenge);
  options.allowCredentials = [];
  const credential = await navigator.credentials.get({ publicKey: options });
  await post("/api/auth/sign-in", { token, credential: plain(credential) });
  location.replace("/");
}

async function enrol() {
  const code = location.hash.slice(1);
  if (!code) throw new Error("This link is not complete. Copy all of it from the server.");
  const { token, options } = await post("/api/auth/enrol/options", { code });
  options.challenge = toBytes(options.challenge);
  options.user.id = toBytes(options.user.id);
  options.excludeCredentials = (options.excludeCredentials || []).map((c) => ({ ...c, id: toBytes(c.id) }));
  const credential = await navigator.credentials.create({ publicKey: options });
  await post("/api/auth/enrol", { code, token, credential: plain(credential) });
  location.replace("/");
}

async function signOut() {
  await post("/api/auth/sign-out", {});
  location.replace("/signin");
}

function onTap(id, action, waiting) {
  const button = document.getElementById(id);
  button.addEventListener("click", async () => {
    button.disabled = true;
    say(waiting, true);
    try {
      if (id !== "sign-out" && !window.PublicKeyCredential) throw new Error("This browser has no passkeys. Use Safari or Chrome.");
      await action();
    } catch (e) {
      if (e.name === "InvalidStateError") say("This device is added already. Sign in instead.");
      else if (e.name === "NotAllowedError") say(id === "enrol"
        ? "Nothing was saved. Try again, and approve with Face ID or Touch ID."
        : "No passkey was used. Try again, or add this device with a new link, as described below.");
      else say(e.message);
      button.disabled = false;
    }
  });
}

function go(path) {
  say("Loading…", true);
  const to = new URL(path, location.href);
  if (to.pathname + to.search !== location.pathname + location.search) { location.assign(to); return; }
  location.hash = to.hash;  // the same page again: assign() would only scroll
  location.reload();
}

if (page === "sign-in") {
  if (location.hash === "#ended") say("Your sign-in has ended. Sign in again.", true);
  onTap("sign-in", signIn, "Signing in…");
}
if (page === "enrol") onTap("enrol", enrol, "Adding this device…");
if (page === "home") onTap("sign-out", signOut, "Signing out…");
if ((page === "rules" || page === "backtest") && document.getElementById("pick")) {
  const day = document.getElementById("day");
  window.addEventListener("pageshow", () => { day.value = day.defaultValue; say(""); });  // after "back" too
  document.getElementById("pick").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!day.value) { say("Choose a day first."); return; }
    go(`/${page}?date=${encodeURIComponent(day.value)}` + (page === "backtest" ? "#result" : ""));
  });
  day.addEventListener("change", () => say(day.value === day.defaultValue ? "" : "Tap Show to see this day.", true));
}
if (message) document.querySelectorAll(".steps a, .menu a").forEach((a) => {
  a.addEventListener("click", (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;  // those open it elsewhere
    a.classList.add("busy");
    say("Loading…", true);
  });
  window.addEventListener("pageshow", () => a.classList.remove("busy"));
});
if (page === "straddle" && document.getElementById("pick")) {
  const day = document.getElementById("day"), time = document.getElementById("time");
  window.addEventListener("pageshow", () => { day.value = day.defaultValue; time.value = time.defaultValue; say(""); });
  document.getElementById("pick").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!day.value || !time.value) { say("Choose a day and a time first."); return; }
    const asked = { date: day.value, time: time.value.slice(0, 5) };
    if (day.value === day.defaultValue) Object.assign(asked, e.target.dataset);  // the strike and expiry he chose
    go("/straddle?" + new URLSearchParams(asked) + "#result");
  });
}
const chart = document.getElementById("chart");
if (chart) {
  const points = JSON.parse(chart.dataset.points), readout = document.getElementById("readout");
  const width = Number(chart.dataset.width);
  let now = -1;
  const price = (v) => (v === null ? "no price"
    : v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const show = (i) => {
    now = Math.max(0, Math.min(points.length - 1, i));
    const [at, both, call, put, index, x] = points[now];
    chart.querySelectorAll(".cross").forEach((l) => { l.setAttribute("x1", x); l.setAttribute("x2", x); l.classList.add("on"); });
    readout.textContent = `${at}  both ${price(both)}, call ${price(call)}, put ${price(put)}, NIFTY ${price(index)}`;
  };
  const follow = (e) => {
    const box = chart.querySelector("svg").getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * width;
    let nearest = 0;
    points.forEach((p, i) => { if (Math.abs(p[5] - x) < Math.abs(points[nearest][5] - x)) nearest = i; });
    show(nearest);
  };
  chart.addEventListener("pointerdown", follow);
  chart.addEventListener("pointermove", follow);
  chart.addEventListener("keydown", (e) => {
    const last = points.length;
    const by = { ArrowLeft: -1, ArrowRight: 1, PageUp: -15, PageDown: 15, Home: -last, End: last }[e.key];
    if (by) { e.preventDefault(); show(now < 0 && e.key !== "End" ? 0 : now + by); }
  });
}
if (document.body.dataset.expires) {
  // leave when the session ends, also if the phone slept in between
  const check = () => { if (Date.now() / 1000 >= Number(document.body.dataset.expires)) location.replace("/signin#ended"); };
  setInterval(check, 15000);
  document.addEventListener("visibilitychange", check);
  window.addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
}
