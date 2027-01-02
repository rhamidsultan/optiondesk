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
  if (!r.ok) throw Object.assign(new Error(data.error || "The server could not do that. Try again."), { values: data.values });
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
  document.body.classList.add("loading");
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
if (page === "more") onTap("sign-out", signOut, "Signing out…");
if ((page === "rules" || page === "backtest") && document.getElementById("pick")) {
  const day = document.getElementById("day");
  window.addEventListener("pageshow", () => { day.value = day.defaultValue; say(""); });  // after "back" too
  document.getElementById("pick").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!day.value) { say("Choose a day first."); return; }
    const run = e.target.dataset.run ? `&run=${e.target.dataset.run}` : "";  // that backtest's settings
    go(`/${page}?date=${encodeURIComponent(day.value)}${run}` + (page === "backtest" ? "#result" : ""));
  });
  day.addEventListener("change", () => say(day.value === day.defaultValue ? "" : "Tap Show to see this day.", true));
}
const LINKS = ".steps a, .menu a, .tabs a";
if (message) {
  document.addEventListener("click", (e) => {  // on the document: a part that is fetched again brings new links
    const a = e.target.closest(LINKS);
    if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;  // those open it elsewhere
    a.classList.add("busy");
    document.body.classList.add("loading");
    say("Loading…", true);
  });
  window.addEventListener("pageshow", () => {
    document.querySelectorAll(".busy").forEach((a) => a.classList.remove("busy"));
    document.body.classList.remove("loading");
  });
}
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
const act = async (button, what) => {
  button.disabled = true;
  say("");
  try { await what(); } catch (e) { say(e.message); button.disabled = false; return e; }
};
const readSettings = (form) => {
  const settings = {};
  for (const field of form.querySelectorAll("[data-setting]")) {
    const kind = field.dataset.kind;
    if (field.value === "") throw new Error(`Fill in “${field.labels[0].firstChild.textContent.trim()}” first.`);
    settings[field.dataset.setting] = kind === "bool" ? field.value === "yes" : kind === "number" ? Number(field.value)
      : field.value.slice(0, 5);
  }
  return settings;
};
const inIndia = (t) => t.toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }) + " IST";
if (page === "runs" || page === "compare") {
  const several = page === "compare", suffix = several ? "-series" : "";
  const ask = document.getElementById("ask"), progress = document.getElementById("progress");
  if (ask) ask.addEventListener("submit", (e) => {
    e.preventDefault();
    if (several) ask.values.removeAttribute("aria-invalid");
    act(ask.querySelector("[type=submit]"), async () => {
      const asked = { from: ask.from.value, to: ask.to.value, settings: readSettings(ask) };
      if (several) Object.assign(asked, { setting: ask.setting.value, values: ask.values.value });
      const { id } = await post(several ? "/api/compare" : "/api/runs", asked);
      say("Starting…", true);
      location.assign((several ? "/compare?id=" : "/runs?id=") + id);
    }).then((wrong) => {  // the form is long: back to where the message stands
      if (!several || !wrong) return;
      if (wrong.values) ask.values.setAttribute("aria-invalid", "true"); else message.tabIndex = -1;
      (wrong.values ? ask.values : message).focus({ preventScroll: true });
      ask.values.scrollIntoView({ block: "center" });
    });
  });
  if (ask && several) {
    const hint = () => { document.getElementById("hint").textContent = ask.setting.selectedOptions[0].dataset.hint; };
    ask.setting.addEventListener("change", hint);
    window.addEventListener("pageshow", hint);
  }
  const spans = ask ? [...ask.querySelectorAll("[data-from]")] : [];
  const mark = () => spans.forEach((b) => b.setAttribute("aria-pressed", b.dataset.from === ask.from.value && b.dataset.to === ask.to.value));
  spans.forEach((b) => b.addEventListener("click", () => { ask.from.value = b.dataset.from; ask.to.value = b.dataset.to; mark(); }));
  if (ask) { mark(); ask.from.addEventListener("change", mark); ask.to.addEventListener("change", mark);
    window.addEventListener("pageshow", mark); }
  const stop = document.getElementById("stop"), remove = document.getElementById("delete");
  if (stop) stop.addEventListener("click", () => act(stop, async () => {
    await post("/api/runs/stop" + suffix, { id: progress.dataset.run });
    location.reload();
  }));
  let asked = 0;
  const text = remove ? remove.textContent : "";
  if (remove) remove.addEventListener("click", () => act(remove, async () => {
    if (Date.now() - asked < 600) { remove.disabled = false; return; }  // a double tap is no answer
    if (remove.dataset.sure !== "yes") {  // a second tap within 5 seconds
      asked = Date.now();
      remove.dataset.sure = "yes";
      remove.textContent = "Tap again to delete it";
      setTimeout(() => { remove.dataset.sure = ""; remove.textContent = text; }, 5000);
      remove.disabled = false;
      return;
    }
    await post("/api/runs/delete" + suffix, { id: message.dataset.run });
    location.replace("/runs");
  }));
  if (progress) {
    let seen = new Date(), lost = false;
    const look = async () => {
      const r = await fetch((several ? "/api/compare?id=" : "/api/runs?id=") + progress.dataset.run).catch(() => null);
      if (r && r.status === 401) { location.replace("/signin#ended"); return; }
      const run = r && r.ok ? await r.json().catch(() => null) : null;
      if (run && lost) say("");
      if (run) seen = new Date();
      else say(`No connection. This is how it stood at ${inIndia(seen)}.`);
      lost = !run;
      if (run && (run.state !== progress.dataset.state)) { location.reload(); return; }
      const done = document.getElementById("done"), bar = document.getElementById("bar");
      if (run && done) { done.textContent = run.done.toLocaleString("en-IN"); bar.value = run.done; }
      setTimeout(look, 2000);
    };
    setTimeout(look, 1000);
  }
}
if (page === "alerts") {
  const change = (what, id, on) => post("/api/alerts/" + what, { id, on });
  const now = async () => new DOMParser().parseFromString(await (await fetch("/alerts")).text(), "text/html");
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-seen-alert]");
    if (button) act(button, async () => {
      await change("seen", button.dataset.seenAlert);
      const alert = button.closest(".alert");
      alert.querySelector(".small").append(" · seen now");
      button.remove();
      alert.focus();
      say("Marked as seen.", true);
    }).then((failed) => { if (failed) { button.focus(); button.scrollIntoView({ block: "nearest" }); } });
  });
  document.querySelectorAll("[data-mute]").forEach((box) => box.addEventListener("change", async () => {
    box.disabled = true;
    try { await change("mute", box.dataset.mute, !box.checked); say("Saved.", true); }
    catch (e) { box.checked = !box.checked; say(e.message); }
    box.disabled = false;
    box.focus();
  }));
  const test = document.getElementById("test");
  if (test) test.addEventListener("click", async () => {
    const before = Number(document.querySelector("[data-alert]")?.dataset.alert || 0);
    await act(test, async () => {
      await change("test");
      say("Asked for. Waiting for Telegram…", true);
      let sent = false, why = "";
      for (let i = 0; i < 10 && !sent; i += 1) {
        await new Promise((done) => setTimeout(done, 2000));
        try {
          const fresh = await now(), found = fresh.querySelector("[data-kind=test]");
          sent = Number(found?.dataset.alert || 0) > before && found.dataset.state !== "not sent";
          why = fresh.querySelector("main .warn")?.textContent || "";
          if (sent) document.getElementById("latest").replaceWith(fresh.getElementById("latest"));
        } catch { why = "No connection to the server."; }
      }
      if (!sent) throw new Error("The test has not been sent yet. " + why);
      say("Sent. Look at your phone.", true);
    });
    test.disabled = false;
    if (document.activeElement === document.body) test.focus({ preventScroll: true });
  });
}
if (page === "paper" || page === "home") {
  const start = document.getElementById("start");
  if (start) start.addEventListener("submit", (e) => {
    e.preventDefault();
    act(start.querySelector("button"), async () => {
      const { id } = await post("/api/paper", { name: document.getElementById("name").value, settings: readSettings(start) });
      say("Starting…", true);
      location.assign("/paper?id=" + id);
    });
  });
  // Close and Stop ask once: a second tap within 5 seconds, but not a double tap, does it.
  let sure = null, asked = 0, seen = new Date();
  const wishOf = (button) => button.dataset.act + button.dataset.rights;
  const now = () => document.getElementById("now"), lost = document.getElementById("lost"), news = document.getElementById("news");
  const forget = () => {
    sure = null;
    document.querySelectorAll("[data-act]").forEach((b) => { b.textContent = b.dataset.text; });
  };
  document.querySelector("main").addEventListener("click", (e) => {
    const button = e.target.closest("[data-act]");
    if (!button || Date.now() - asked < 600) return;
    const wish = wishOf(button), text = button.dataset.text;
    now().querySelectorAll(".said").forEach((p) => { p.textContent = ""; });
    asked = Date.now();
    if (sure !== wish) {
      forget();
      sure = wish;
      button.textContent = `Tap again to ${text[0].toLowerCase()}${text.slice(1)}`;
      const mine = asked;
      setTimeout(() => { if (asked === mine) forget(); }, 5000);
      return;
    }
    forget();
    act(button, async () => {
      try {
        await post("/api/paper/" + button.dataset.act, { id: now().dataset.id, rights: button.dataset.rights });
      } catch (e) {  // the reason stands above the buttons, where he is looking
        now().querySelector(".said").textContent = e.message;
        button.disabled = false;
        return;
      }
      await renew();
    });
  });
  // The part that changes during the day is fetched again when there is something new; the rest of the page stays.
  const renew = async () => {
    const text = await fetch(location.href).then((p) => (p.ok ? p.text() : "")).catch(() => "");
    const fresh = text && new DOMParser().parseFromString(text, "text/html").getElementById("now");
    if (!fresh || sure !== null) return;
    const old = now(), held = old.contains(document.activeElement) ? document.activeElement : null;
    const same = held && (held.dataset.act ? [...fresh.querySelectorAll("[data-act]")].find((b) => wishOf(b) === wishOf(held))
      : [...fresh.querySelectorAll("a")].find((a) => a.href === held.href));
    if (fresh.dataset.news !== old.dataset.news) news.textContent = fresh.dataset.news;
    const said = old.querySelector(".said"), place = fresh.querySelector(".said");
    if (said && place) place.textContent = said.textContent;  // why something was refused stays until the next tap
    old.replaceWith(fresh);
    if (same) same.focus({ preventScroll: true });
  };
  const look = async () => {
    const r = await fetch("/api/paper").catch(() => null);
    if (r && r.status === 401) { location.replace("/signin#ended"); return; }
    const state = r && r.ok ? await r.json().catch(() => null) : null;
    if (state) seen = new Date();
    lost.hidden = !!state;
    lost.textContent = state ? "" : `No connection. What you see is old: it is how it stood at ${inIndia(seen)}.`;
    if (state && state.seen !== now().dataset.seen && sure === null) await renew();
    setTimeout(look, 2000);
  };
  if (now()) setTimeout(look, 2000);
}
const chart = document.getElementById("chart");
if (chart) {
  const points = JSON.parse(chart.dataset.points), readout = document.getElementById("readout");
  const width = Number(chart.dataset.width);
  let now = -1;
  const price = (v) => (v === null ? "no price"
    : v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const rupees = (v) => (v < 0 ? "−₹" : "₹") + price(Math.abs(v));
  const place = points[0].length - 1;  // where a point stands from left to right
  const show = (i) => {
    now = Math.max(0, Math.min(points.length - 1, i));
    const [at, both, call, put, index] = points[now], x = points[now][place];
    chart.querySelectorAll(".cross").forEach((l) => { l.setAttribute("x1", x); l.setAttribute("x2", x); l.classList.add("on"); });
    readout.textContent = chart.dataset.kind === "total" ? `${at}: ${rupees(both)} in all, ${rupees(call)} that day`
      : `${at}  both ${price(both)}, call ${price(call)}, put ${price(put)}, NIFTY ${price(index)}`;
  };
  const follow = (e) => {
    const box = chart.querySelector("svg").getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * width;
    let nearest = 0;
    points.forEach((p, i) => { if (Math.abs(p[place] - x) < Math.abs(points[nearest][place] - x)) nearest = i; });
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
