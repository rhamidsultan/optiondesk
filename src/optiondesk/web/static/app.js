"use strict";
// Passkey sign-in (PBI B-19). Binary fields travel as base64url text.
const page = document.body.dataset.page;
const say = (text) => { document.getElementById("message").textContent = text; };
const toBytes = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const toText = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

async function post(path, body) {
  let r;
  try {
    r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("The server did not answer. Check your connection and try again.");
  }
  if (r.status === 401) { location.replace("/signin"); throw new Error("Sign in again."); }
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

function onTap(id, action) {
  const button = document.getElementById(id);
  button.addEventListener("click", async () => {
    button.disabled = true;
    say("");
    try {
      if (id !== "sign-out" && !window.PublicKeyCredential) throw new Error("This browser has no passkeys. Use Safari or Chrome.");
      await action();
    } catch (e) {
      if (e.name === "InvalidStateError") say("This device is added already. Sign in instead.");
      else if (e.name === "NotAllowedError") say("Cancelled, or no passkey for this address on this device.");
      else say(e.message);
      button.disabled = false;
    }
  });
}

if (page === "sign-in") onTap("sign-in", signIn);
if (page === "enrol") onTap("enrol", enrol);
if (page === "home") {
  onTap("sign-out", signOut);
  // leave when the session ends, also if the phone slept in between
  const check = () => { if (Date.now() / 1000 >= Number(document.body.dataset.expires)) location.replace("/signin"); };
  setInterval(check, 15000);
  document.addEventListener("visibilitychange", check);
  window.addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
}
