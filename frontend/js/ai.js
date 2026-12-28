// The AI models settings: which model is used, help with local AI, and company keys.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate, fillSelect, showWhere } from "./dom.js";
import { drawModels, setUpModels, showModels } from "./models.js";
import { companyOf, isInstalled, modelChoices, state, whereText } from "./state.js";

let tellPage = () => {};
const say = (text) => { $("ai-message").textContent = text; };

// Local AI is checked often. Companies are only asked when the page or these settings open.
export async function checkAI({ companies = false, refresh = false } = {}) {
  const [ai, found] = await Promise.allSettled([
    api.status(), companies ? api.companies(refresh) : state.companies,
  ]);
  const before = JSON.stringify([state.ai, state.companies]);
  state.ai = ai.status === "fulfilled" ? ai.value
    : { ...state.ai, running: false, models: [], error: ai.reason.message, lost: true };
  if (found.status === "fulfilled") state.companies = found.value;
  draw();
  if (companies) drawCompanies();
  // Leave the rest of the page alone when nothing changed, since someone may be using it.
  if (JSON.stringify([state.ai, state.companies]) !== before) tellPage();
}

function draw() {
  const { running, default_model: model, error, lost } = state.ai;
  const company = companyOf(model);

  // Don't redraw a menu while it's being used.
  if (document.activeElement !== $("ai-model")) {
    fillSelect($("ai-model"), modelChoices(model), model);
  }
  const where = whereText([model], "Your text");
  showWhere($("ai-where"), where.text, where.outside);

  // Local help is only about local models, even while a company's model is chosen.
  const missing = running && !company && !isInstalled(model);
  $("ai-summary").textContent = !running ? error
    : missing ? `${model} isn't installed. Download it below, or use another model.`
      : state.ai.models.length ? "Free, and your text stays here." : "There is no model here yet. Download one below.";
  $("ai-help").hidden = lost || running;
  drawModels({ use });
}

function drawCompanies() {
  const open = new Set([...$("company-list").querySelectorAll("details[open] [data-name]")].map((e) => e.textContent));
  $("company-list").replaceChildren(...state.companies.map((company) => {
    const { element, part } = copyTemplate("company-template");
    const { id, name, key_set: hasKey, models, error } = company;
    const field = part("key");
    field.id = `key-${id}`;
    part("label").htmlFor = field.id;
    part("name").textContent = name;
    // Keep a company open that is being worked on.
    element.querySelector("details").open = open.has(name) || wanted === id;
    part("about").hidden = id !== "groq";
    part("state").textContent = error ?? (hasKey ? `Key saved, ${models.length} models` : "No key");
    part("state").classList.toggle("text-fault", Boolean(error));
    part("label").textContent = hasKey ? `Replace the ${name} API key` : `${name} API key`;
    part("save").setAttribute("aria-label", `Save ${name} key`);
    part("remove").setAttribute("aria-label", `Remove ${name} key`);
    part("remove").hidden = !hasKey;
    part("get").hidden = hasKey;
    part("link").href = company.keys_page;
    part("link").textContent = `Get a key from ${name}`;

    // Keys are only ever typed on the computer itself.
    part("elsewhere").hidden = state.here;
    element.querySelector("form").hidden = !state.here;
    element.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      say("");
      const key = field.value;
      part("save").disabled = true;
      part("state").textContent = "Checking the key";
      try {
        await api.saveKey(id, key);
        field.value = "";
        document.activeElement?.blur(); // so that the menu of models can be redrawn
        await checkAI({ companies: true });
        suggestModel(id, name);
      } catch (problem) {
        say(problem.message);
        part("state").textContent = hasKey ? "Your earlier key is still saved" : "No key";
        part("save").disabled = false;
      }
    });
    part("remove").addEventListener("click", async () => {
      const sure = await confirmDelete(`Remove the ${name} key?`,
        `Agentic AI 102 can't use ${name} until you add a key again. This doesn't cancel the key at ${name}.`,
        "Remove key", "Keep key");
      if (!sure) return;
      try {
        await api.removeKey(id);
        await checkAI({ companies: true });
      } catch (problem) {
        say(problem.message);
      }
    });
    return element;
  }));
}

// A key alone changes nothing, because the person chooses when text may go to a company.
// So say what is left to do, and put them on the menu where it's done.
function suggestModel(id, name) {
  if (companyOf(state.ai.default_model)?.id === id) return $(`key-${id}`)?.focus();
  $("ai-next").textContent = `${name} key saved. To use it, choose a ${name} model here.`;
  $("ai-next").hidden = false;
  $("ai-model").scrollIntoView({ block: "center" });
  $("ai-model").focus({ preventScroll: true });
}

// Called whenever the page changes view.
let showing = false;
export function showAI(open) {
  if (open === showing) return;
  showing = open;
  showModels(open);
  say("");
  $("ai-next").hidden = true;
  // Don't leave a typed key sitting in the page.
  $("company-list").replaceChildren();
  if (!open) return;
  drawCompanies();
  if (wanted) {
    const field = $(`key-${wanted}`);
    field?.scrollIntoView({ block: "center" });
    if (state.here) field?.focus({ preventScroll: true });
    wanted = null;
  }
  checkAI({ companies: true });
}

// Use this model for every answer from now on.
export async function chooseModel(name) {
  state.profile = await api.saveSettings({ default_model: name });
  state.ai.default_model = name;
  draw();
  tellPage();
}

// Show this company's key as soon as these settings are open.
let wanted = null;
export function openCompany(id) { wanted = id; }

async function use(name) {
  say("");
  $("ai-next").hidden = true;
  try {
    await chooseModel(name);
  } catch (problem) {
    say(problem.message);
  }
  if (document.activeElement === $("ai-model")) $("ai-model").value = state.ai.default_model;
  draw();
  tellPage();
}

export function setUpAI({ onChange }) {
  tellPage = onChange;
  $("ai-recheck").addEventListener("click", () => { say(""); checkAI({ companies: true, refresh: true }); });
  $("ai-model").addEventListener("change", (event) => use(event.target.value));
  setUpModels({ onRefresh: () => checkAI() });
  // Notice when Ollama is started or stopped while the page is open.
  setInterval(() => { if (!document.hidden) checkAI(); }, 20000);
}
