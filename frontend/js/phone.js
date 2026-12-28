// The Phone settings: let the Android app in, or shut it out again. Only on the computer.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate } from "./dom.js";
import { state } from "./state.js";

const day = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
let shown = null;
let timer = 0;

const say = (text) => { $("phone-message").textContent = text; };

export async function checkPhone() {
  shown = await api.phone().catch(() => ({ here: false }));
  // `alone` means that the whole factory runs inside the Android app. Keys are added there too.
  state.here = shown.here || Boolean(shown.alone);
  state.device = shown.alone ? "phone" : "computer";
  document.documentElement.dataset.runsOn = state.device;
  for (const word of document.querySelectorAll("[data-device]")) word.textContent = state.device;
  for (const part of document.querySelectorAll("[data-computer-only]")) part.hidden = shown.alone;
  // The Android app catches this link, and switches between itself and a computer.
  $("switch-place").hidden = !shown.alone && !shown.paired;
  $("switch-place").textContent = shown.alone ? "Use a computer" : "Use this phone alone";
  $("phone-link").hidden = !shown.here;
  if (shown.here) draw();
}

function draw() {
  $("phone-switch").textContent = shown.on ? "Turn off phone access" : "Turn on phone access";
  $("phone-switch").classList.toggle("btn-main", !shown.on);
  $("phone-switch").classList.toggle("btn-plain", shown.on);
  $("phone-on").hidden = !shown.on;
  $("phone-address").textContent = shown.addresses.map((address) => `${address}:${shown.port}`).join(" or ")
    || "No home network was found. Connect this computer to your Wi-Fi.";
  $("phone-none").hidden = shown.phones.length > 0;
  $("phone-list").replaceChildren(...shown.phones.map((phone) => {
    const { element, part } = copyTemplate("phone-template");
    part("name").textContent = phone.name;
    part("about").textContent = `Last used ${day.format(phone.seen * 1000)}`;
    part("remove").setAttribute("aria-label", `Remove ${phone.name}`);
    part("remove").addEventListener("click", async () => {
      if (!await confirmDelete(`Remove ${phone.name}?`, "It can't use the factory until you connect it again.", "Remove")) return;
      await attempt(() => api.removePhone(phone.id));
    });
    return element;
  }));
}

function hideCode() {
  $("phone-code-box").hidden = true;
  $("phone-code").textContent = "";
}

async function attempt(action) {
  say("");
  try {
    await action();
  } catch (problem) {
    say(problem.message);
  }
  await checkPhone();
}

// Called when the page changes view. A code never stays on the screen for longer than needed.
export function showPhone(open) {
  clearInterval(timer);
  hideCode();
  say("");
  if (!open) return;
  checkPhone();
  timer = setInterval(async () => {
    const before = shown.phones?.length;
    await checkPhone();
    if (shown.phones?.length > before) hideCode(); // the phone is in
  }, 3000);
}

export function setUpPhone() {
  $("phone-switch").addEventListener("click", async () => {
    $("phone-switch").disabled = true;
    hideCode();
    await attempt(() => api.phoneAccess(!shown.on));
    $("phone-switch").disabled = false;
  });
  $("phone-code-button").addEventListener("click", () => attempt(async () => {
    const { code, seconds } = await api.phoneCode();
    $("phone-code").textContent = code;
    $("phone-code-box").hidden = false;
    setTimeout(() => { if ($("phone-code").textContent === code) hideCode(); }, seconds * 1000);
  }));
}
