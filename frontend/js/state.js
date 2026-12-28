// What the page currently knows. Loaded from the backend, never invented here.

import { api } from "./api.js";

export const state = {
  ai: { running: false, models: [], default_model: "", error: null },
  profile: { name: "", welcomed: true, last_models: {} }, // the name to use, and the last model of each company
  skills: [], // name, type and size of every skill, without its text
  here: true, // false in the phone app, where keys and phones can't be managed
  device: "computer", // "phone" when the whole factory runs inside the Android app
  companies: [], // Grok, OpenAI, Gemini, Claude and Groq: whether a key is set, and their models
};

export async function loadFactory() {
  [state.skills, state.profile] = await Promise.all([api.skills(), api.settings()]);
}

// ---- Models ----
// "qwen3.5:4b" runs on this computer. "groq::llama" belongs to an outside company.

const fullName = (model) => (model.includes(":") ? model : `${model}:latest`);
export const isInstalled = (model) =>
  state.ai.models.some((found) => fullName(found.name) === fullName(model));

// Why these models can't answer right now, in a few words, or null when they can.
export function problemWith(models) {
  if (!state.ai.default_model) return null; // nothing is known yet
  for (const model of models) {
    const company = companyOf(model);
    if (company?.key_set === false) return `${company.name} needs a key.`;
    if (!company && !state.ai.running) return state.device === "phone" ? "The AI on this phone is still starting." : "Local AI is off.";
    if (!company && !isInstalled(model)) return `The model ${model} isn't installed yet.`;
  }
  return null;
}

const companyNames = { grok: "Grok", openai: "OpenAI", gemini: "Gemini", claude: "Claude", groq: "Groq" };

// The company a model belongs to, or null for a model on this computer.
export function companyOf(model) {
  const at = model.indexOf("::");
  if (at < 0) return null;
  const id = model.slice(0, at);
  return state.companies.find((company) => company.id === id)
    ?? { id, name: companyNames[id] ?? id, key_set: false, models: [] };
}

export function modelLabel(model) {
  const company = companyOf(model);
  if (!company) return `${model}, on this ${state.device}`;
  const name = company.models.find((m) => m.id === model)?.name ?? model.split("::")[1];
  return `${name}, from ${company.name}`;
}

// The choices for a model menu. The chosen one is always in it, so that opening the
// menu never changes it silently.
export function modelChoices(chosen) {
  const groups = [];
  const local = state.ai.models.map((m) => [m.name, `${m.name} (${(m.size / 1e9).toFixed(1)} GB)`]);
  if (chosen && !companyOf(chosen) && !local.some(([name]) => name === chosen)) {
    local.unshift([chosen, isInstalled(chosen) ? chosen : `${chosen} (not found)`]);
  }
  if (local.length) groups.push({ group: `On this ${state.device}`, options: local });

  const mine = chosen ? companyOf(chosen) : null;
  const companies = [...state.companies];
  if (mine && !companies.some((company) => company.id === mine.id)) companies.push(mine);
  for (const company of companies) {
    const options = company.models.map((m) => [m.id, m.name]);
    if (company.id === mine?.id && !options.some(([id]) => id === chosen)) {
      const why = company.key_set ? "not listed" : "needs a key";
      options.unshift([chosen, `${chosen.split("::")[1]} (${why})`]);
    }
    if (options.length) groups.push({ group: `${company.name}, outside company`, options });
  }
  return groups;
}

export const list = new Intl.ListFormat("en", { type: "conjunction" });

// Where text goes when these models are used. With `count`, `models` has one entry for each
// request, and the sentence says how many outside companies will get. `plural` is for a subject
// like "Your message and the page".
export function whereText(models, subject, { count = false, plural = false } = {}) {
  const outside = models.map(companyOf).filter(Boolean);
  const names = [...new Set(outside.map((company) => company.name))];
  if (!names.length) return { text: `${subject} ${plural ? "stay" : "stays"} on this ${state.device}.`, outside: false };
  const requests = count ? ` in ${outside.length} ${outside.length === 1 ? "request" : "requests"}` : "";
  const charge = names.length > 1 ? "They may charge you." : "It may charge you.";
  return { text: `${subject} ${plural ? "go" : "goes"} to ${list.format(names)}${requests}. ${charge}`, outside: true };
}
