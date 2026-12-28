// Local models: what is installed, and downloading more through Ollama.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate } from "./dom.js";
import { state } from "./state.js";

// Ollama has no official way for an app to search its library, so searching happens on
// ollama.com itself. This short list only helps with a first model. Sizes are from there.
const suggestions = [
  { name: "qwen3.5:0.8b", size: "up to 1.3 GB", about: "For computers with little memory" },
  { name: "llama3.2:1b", size: "1.3 GB", about: "Small and quick" },
  { name: "llama3.2:3b", size: "2.0 GB", about: "A step up from the smallest" },
  { name: "qwen3.5:2b", size: "up to 3.1 GB", about: "A step up from the smallest" },
  { name: "qwen3.5:4b", size: "up to 4.0 GB", about: "This app's usual choice, and it can look at pictures. For about 8 GB of memory" },
];

// For the app on a phone, where memory is short and every word takes longer.
const phoneSuggestions = [
  { name: "qwen3:0.6b", size: "523 MB", about: "Only for phones with little memory. It often gets facts wrong" },
  { name: "gemma3:1b", size: "806 MB", about: "Small, for phones with 6 GB of memory" },
  { name: "qwen3.5:2b-q4_K_M", size: "1.9 GB", about: "Better answers, and it can look at pictures. For phones with 8 GB of memory or more" },
  { name: "llama3.2:3b", size: "2.0 GB", about: "Better answers, for phones with 8 GB of memory or more" },
  { name: "qwen3.5:4b", size: "up to 4.0 GB", about: "The best of these, but slower. It can look at pictures. For phones with 12 GB of memory or more" },
];

const gb = (bytes) => (bytes >= 1e8 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.round(bytes / 1e6)} MB`);
const busy = (item) => ["waiting", "downloading", "checking"].includes(item.status);
const say = (text) => { $("model-message").textContent = text; };

let downloads = [];
let timer = 0;
let showing = false;
let refresh = async () => {}; // checks Ollama again and redraws the page

export function drawModels({ use }) {
  $("models").hidden = !state.ai.running;
  $("model-list").replaceChildren(...state.ai.models.map((model) => {
    const { element, part } = copyTemplate("model-template");
    const used = model.name === state.ai.default_model;
    part("name").textContent = model.name;
    part("about").textContent = [model.size && gb(model.size), model.parameters && `${model.parameters} parameters`, model.quantization, model.vision && "can look at pictures"]
      .filter(Boolean).join(", ");
    part("current").hidden = !used;
    part("use").hidden = used;
    part("use").setAttribute("aria-label", `Use ${model.name}`);
    part("use").addEventListener("click", () => use(model.name));
    part("delete").setAttribute("aria-label", `Delete ${model.name}`);
    part("delete").addEventListener("click", () => remove(model.name));
    return element;
  }));
  drawSearch();
}

async function remove(name) {
  if (!await confirmDelete(`Delete ${name}?`, `It frees space on the ${state.device}. You can download it again later.`)) return;
  try {
    await api.removeModel(name);
  } catch (problem) {
    say(problem.message);
  }
  await refresh();
}

// Typing filters the short list, and offers the same words to the search on ollama.com.
function drawSearch() {
  const typed = $("model-name").value.trim();
  const link = $("model-search");
  link.textContent = typed ? `Search ollama.com for "${typed}"` : "See all models on ollama.com";
  link.href = typed ? `https://ollama.com/search?q=${encodeURIComponent(typed)}` : "https://ollama.com/search";
  const have = new Set([...state.ai.models.map((m) => m.name), ...downloads.filter(busy).map((d) => d.model)]);
  const words = typed.toLowerCase();
  const found = (state.device === "phone" ? phoneSuggestions : suggestions).filter(({ name, about }) =>
    !have.has(name) && `${name} ${about}`.toLowerCase().includes(words));
  $("suggestions").hidden = !found.length;
  $("suggestion-list").replaceChildren(...found.map(({ name, size, about }) => {
    const { element, part } = copyTemplate("item-template");
    part("name").textContent = name;
    part("about").textContent = `${about}, ${size}`;
    part("open").setAttribute("aria-label", `Download ${name}, ${size}`);
    part("open").addEventListener("click", () => download(name));
    return element;
  }));
}

async function download(name) {
  say("");
  $("model-download").disabled = true;
  try {
    await api.downloadModel(name);
    $("model-name").value = "";
  } catch (problem) {
    say(problem.message);
  } finally {
    $("model-download").disabled = false;
  }
  await look();
}

function stateWords(item) {
  if (item.status === "waiting") return "Starting";
  if (item.status === "checking") return "Checking the download";
  if (item.status === "done") return "Installed";
  if (item.status === "failed") return item.error;
  const amount = item.total ? `${gb(item.done)} of ${gb(item.total)}` : "";
  return item.status === "stopped" ? `Stopped${amount && ` at ${amount}`}` : `${percent(item)}%, ${amount}`;
}

const percent = (item) => (item.total ? Math.floor((100 * item.done) / item.total) : 0);

function drawDownloads() {
  $("download-list").replaceChildren(...downloads.map((item) => {
    const { element, part } = copyTemplate("download-template");
    part("name").textContent = item.model;
    part("state").textContent = stateWords(item);
    part("state").classList.toggle("text-fault", item.status === "failed");
    part("bar").hidden = !busy(item);
    part("bar").setAttribute("aria-label", `Download of ${item.model}`);
    if (item.total) part("bar").value = percent(item);
    part("again").hidden = !["failed", "stopped"].includes(item.status);
    part("again").setAttribute("aria-label", `Try ${item.model} again`);
    part("again").addEventListener("click", () => download(item.model));
    part("stop").textContent = busy(item) ? "Stop" : "Hide";
    part("stop").setAttribute("aria-label", `${busy(item) ? "Stop" : "Hide"} the download of ${item.model}`);
    part("stop").addEventListener("click", async () => {
      await api.stopDownload(item.id).catch((problem) => say(problem.message));
      await look();
    });
    return element;
  }));
}

// Ask how the downloads are doing, and keep asking while one is running and in view.
async function look() {
  clearTimeout(timer);
  const before = downloads;
  try {
    downloads = await api.downloads();
    const news = JSON.stringify(downloads) !== JSON.stringify(before);
    // Leave the row alone while its button has the focus, unless something changed.
    if (news) {
      const label = $("download-list").contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
      drawDownloads();
      if (label) [...$("download-list").querySelectorAll("button")].find((b) => b.getAttribute("aria-label") === label)?.focus();
      drawSearch();
    }
    const finished = downloads.some((item) => item.status === "done"
      && before.some((old) => old.id === item.id && busy(old)));
    if (finished) await refresh();
  } catch { /* the page already says when the backend is gone */ }
  clearTimeout(timer);
  if (showing && downloads.some(busy)) timer = setTimeout(look, 700);
}

export function showModels(open) {
  showing = open;
  clearTimeout(timer);
  say("");
  $("model-name").value = "";
  if (open) look();
}

export function setUpModels({ onRefresh }) {
  refresh = onRefresh;
  $("model-name").addEventListener("input", () => { say(""); drawSearch(); });
  $("model-form").addEventListener("submit", (event) => {
    event.preventDefault();
    if (!$("model-name").value.trim()) return say("Type the name of a model first.");
    download($("model-name").value);
  });
}
