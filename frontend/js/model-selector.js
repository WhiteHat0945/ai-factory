// ModelSelector: the small button beside Send. It shows the model that answers, and opens the list
// of all that can be used: what is installed here, read from Ollama, and the outside companies.

import { api } from "./api.js";
import { checkAI, chooseModel, openCompany } from "./ai.js";
import { $, confirmDelete, copyTemplate } from "./dom.js";
import { companyOf, isInstalled, state } from "./state.js";

// Letters in one style for every company, and not their logos, which belong to them.
const MARKS = { grok: "Gk", openai: "OA", gemini: "Ge", claude: "Cl", groq: "Gq" };
const gb = (bytes) => (bytes >= 1e8 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`);

let getChat = () => null;
let checking = false;
let choosing = ""; // the model that was pressed, until the answer is there
let problem = "";

const isOpen = () => $("model-menu").matches(":popover-open");

// "qwen3.5:2b-q4_K_M" is "qwen3.5 2b" on the button.
export function shortName(model) {
  const company = companyOf(model);
  if (company) return company.models.find((found) => found.id === model)?.name ?? model.split("::")[1];
  const [name, tag = ""] = model.split("/").at(-1).split(":");
  const size = tag.replace(/-(q\d\w*|fp16|bf16|instruct|it|chat).*$/i, "");
  return size && size !== "latest" ? `${name} ${size}` : name;
}

export function drawSelector() {
  const model = state.ai.default_model;
  const company = companyOf(model);
  $("model-now").textContent = model ? shortName(model) : "Choose a model";
  $("model-button").toggleAttribute("data-outside", Boolean(company));
  $("model-button").setAttribute("aria-label", model
    ? `Model: ${shortName(model)}, ${company ? `online, from ${company.name}` : `on this ${state.device}`}. Change it` : "Choose a model");
  if (isOpen()) drawList();
}

function row({ model, name, about, disabled }) {
  const { element, part } = copyTemplate("model-choice-template");
  const current = model === state.ai.default_model;
  element.dataset.model = model;
  element.disabled = disabled || Boolean(choosing);
  if (current) element.setAttribute("aria-current", "true");
  part("name").textContent = name;
  part("about").textContent = choosing === model ? "Checking" : about ?? "";
  element.addEventListener("click", () => choose(model));
  return element;
}

const line = (text, className = "hint px-3 py-2") => Object.assign(document.createElement("p"), { textContent: text, className });

function link(text, press) {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: text, className: "btn-quiet" });
  button.addEventListener("click", press);
  return button;
}

function goTo(company) {
  $("model-menu").hidePopover();
  if (company) openCompany(company);
  location.hash = "ai";
}

function localPart() {
  const { running, models, error, lost } = state.ai;
  const out = [];
  if (checking && !running && !lost && !error) out.push(line(`Looking for models on this ${state.device}`));
  else if (!running) out.push(line(error ?? "The local AI isn't answering."));
  else if (!models.length) out.push(line(`No model is installed on this ${state.device} yet.`));
  out.push(...models.map((model) => row({
    model: model.name, name: shortName(model.name),
    about: [model.size && gb(model.size), model.vision && "sees pictures"].filter(Boolean).join(", "),
  })));
  out.push(link(running && !models.length ? "Download a model" : "Manage models", () => goTo()));
  return out;
}

function companyPart(company) {
  const { element, part } = copyTemplate("provider-template");
  const { id, name, key_set: hasKey, models, error } = company;
  const ready = hasKey && !error && models.length > 0;
  element.dataset.provider = id;
  element.dataset.state = ready ? "ready" : hasKey ? "error" : "off";
  part("mark").textContent = MARKS[id] ?? name.slice(0, 2);
  part("name").textContent = name;
  part("state").textContent = ready ? `${models.length} ${models.length === 1 ? "model" : "models"}`
    : checking && hasKey ? "Checking" : hasKey ? "Unavailable" : "API key required";
  if (!ready) {
    // Nothing to open: a muted row, and what can be done about it.
    const plain = document.createElement("div");
    plain.className = element.className;
    Object.assign(plain.dataset, element.dataset);
    const head = element.querySelector("summary > span");
    plain.append(head);
    if (hasKey) plain.append(line(error ?? `${name} lists no models for your key.`, "hint px-3 pb-1 pl-12"));
    if (state.here) {
      const button = link(hasKey ? "Check the key" : "Add key", () => goTo(id));
      button.setAttribute("aria-label", hasKey ? `Check the ${name} key` : `Add a ${name} key`);
      head.append(button);
    }
    return plain;
  }
  const usual = state.profile.last_models?.[id];
  const sorted = [...models].sort((one, other) => (other.id === usual) - (one.id === usual));
  element.open = companyOf(state.ai.default_model)?.id === id || opened.has(id);
  element.addEventListener("toggle", () => (element.open ? opened.add(id) : opened.delete(id)));
  part("models").append(...sorted.map((model) => row({
    model: model.id, name: model.name, about: [model.id === usual && models.length > 1 && "used last", model.vision && "sees pictures"].filter(Boolean).join(", "),
  })));
  return element;
}

const opened = new Set();

function drawList() {
  const focused = document.activeElement?.closest?.("#model-menu [data-model]")?.dataset.model;
  const top = $("model-menu").scrollTop;
  $("local-title").textContent = `On this ${state.device}`;
  $("model-local").replaceChildren(...localPart());
  // Groq runs other makers' models and isn't Grok, so it only shows for people who use it.
  const companies = state.companies.filter((company) => company.id !== "groq" || company.key_set);
  $("model-online").replaceChildren(...(companies.length ? companies.map(companyPart) : [line(checking ? "Checking" : "The companies couldn't be checked.")]));
  $("model-problem").textContent = problem;
  $("model-menu").scrollTop = top;
  if (focused) $("model-menu").querySelector(`[data-model="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
}

async function choose(model) {
  if (choosing) return;
  if (model === state.ai.default_model) return $("model-menu").hidePopover();
  const company = companyOf(model);
  const from = companyOf(state.ai.default_model);
  // A chat that is already here goes along with the next message, so ask before that is somewhere new.
  if (company && company.id !== from?.id && getChat()?.turns.length) {
    $("model-menu").hidePopover();
    const sure = await confirmDelete(`Use ${company.name} in this chat?`,
      `With your next message, the earlier messages of this chat and its files go to ${company.name} too, and it may charge you. For a fresh start, open a new chat first.`,
      `Use ${company.name}`, "Keep the model");
    $("model-button").focus();
    if (!sure) return;
  }
  problem = "";
  choosing = model;
  drawSelector();
  try {
    await chooseModel(model);
    if (isOpen()) $("model-menu").hidePopover();
  } catch (refused) {
    problem = refused.message;
    if (!isOpen()) open();
  } finally {
    choosing = "";
    drawSelector();
  }
}

function place() {
  const button = $("model-button").getBoundingClientRect();
  const menu = $("model-menu").style;
  const wide = Math.min(352, innerWidth - 16);
  menu.width = `${wide}px`;
  menu.left = `${Math.max(8, Math.min(button.right - wide + 24, innerWidth - wide - 8))}px`;
  const above = button.top - 16;
  if (above > 260 || above > innerHeight - button.bottom) {
    menu.bottom = `${innerHeight - button.top + 8}px`;
    menu.top = "auto";
    menu.maxHeight = `${Math.min(520, above - 48)}px`;
  } else {
    menu.top = `${button.bottom + 8}px`;
    menu.bottom = "auto";
    menu.maxHeight = `${innerHeight - button.bottom - 24}px`;
  }
}

async function open() {
  checking = true;
  $("model-menu").showPopover();
  place();
  drawList();
  $("model-menu").querySelector("[aria-current], button:not(:disabled)")?.focus({ preventScroll: true });
  $("model-menu").querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
  await checkAI({ companies: true });
  state.profile = await api.settings().catch(() => state.profile);
  checking = false;
  drawSelector();
}

export function setUpSelector({ chat }) {
  getChat = chat;
  $("model-button").addEventListener("click", () => (isOpen() ? $("model-menu").hidePopover() : (problem = "", open())));
  $("model-menu").addEventListener("toggle", (event) => {
    $("model-button").setAttribute("aria-expanded", String(event.newState === "open"));
  });
  $("model-menu").addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); $("model-menu").hidePopover(); return $("model-button").focus(); }
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const all = [...$("model-menu").querySelectorAll("button:not(:disabled), summary")].filter((item) => item.checkVisibility());
    all[(all.indexOf(document.activeElement) + step + all.length) % all.length]?.focus();
  });
  document.addEventListener("click", (event) => {
    if (isOpen() && !event.composedPath().some((node) => node === $("model-menu") || node === $("model-button"))) $("model-menu").hidePopover();
  });
  addEventListener("resize", () => { if (isOpen()) place(); });
  addEventListener("hashchange", () => { if (isOpen()) $("model-menu").hidePopover(); });
}

export const canUse = (model) => {
  const company = companyOf(model);
  return company ? company.models.some((found) => found.id === model) : isInstalled(model);
};
