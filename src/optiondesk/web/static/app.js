"use strict";
// Passkey sign-in (PBI B-19) and the day picker of the rules page (F-19). Binary fields travel as base64url text.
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

if (page === "sign-in") {
  if (location.hash === "#ended") say("Your sign-in has ended. Sign in again.", true);
  onTap("sign-in", signIn, "Signing in…");
}
if (page === "enrol") onTap("enrol", enrol, "Adding this device…");
if (page === "home") onTap("sign-out", signOut, "Signing out…");
if (page === "rules") {
  const day = document.getElementById("day");
  window.addEventListener("pageshow", () => { day.value = day.defaultValue; say(""); });  // after "back" too
  document.getElementById("pick").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!day.value) { say("Choose a day first."); return; }
    say("Loading…", true);
    location.assign("/rules?date=" + encodeURIComponent(day.value));
  });
  day.addEventListener("change", () => say(day.value === day.defaultValue ? "" : "Tap Show to see this day.", true));
  document.querySelectorAll(".steps a").forEach((a) => a.addEventListener("click", (e) => {
    if (!(e.metaKey || e.ctrlKey || e.shiftKey)) say("Loading…", true);  // those open it elsewhere
  }));
}
if (document.body.dataset.expires) {
  // leave when the session ends, also if the phone slept in between
  const check = () => { if (Date.now() / 1000 >= Number(document.body.dataset.expires)) location.replace("/signin#ended"); };
  setInterval(check, 15000);
  document.addEventListener("visibilitychange", check);
  window.addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
}
