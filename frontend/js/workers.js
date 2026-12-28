// The Workers view and the worker editor.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate, fillSelect, setUpEditor, showWhere } from "./dom.js";
import { loadFactory, modelChoices, modelLabel, state, whereText } from "./state.js";

let editing = null; // the worker being changed, or null for a new one
let editor;

export function drawWorkers() {
  $("worker-list").replaceChildren(...state.workers.map((worker) => {
    const { element, part } = copyTemplate("item-template");
    part("name").textContent = worker.name;
    part("about").textContent = worker.instructions;
    part("more").textContent = worker.model ? modelLabel(worker.model) : "";
    part("open").addEventListener("click", () => open(worker));
    return element;
  }));
}

function open(worker) {
  editing = worker;
  $("worker-dialog-title").textContent = worker ? `Edit ${worker.name}` : "New worker";
  $("worker-name").value = worker?.name ?? "";
  $("worker-instructions").value = worker?.instructions ?? "";
  $("worker-temperature").value = worker?.temperature ?? 0.7;
  showTemperature();
  const own = worker?.model ?? "";
  fillSelect($("worker-model"), [["", "The same as every worker"], ...modelChoices(own)], own);
  showWorkerWhere();
  editor.open(Boolean(worker));
}

const showTemperature = () => {
  $("worker-temperature-value").textContent = Number($("worker-temperature").value).toFixed(1);
};

function showWorkerWhere() {
  const where = whereText([$("worker-model").value || state.ai.default_model], "What this worker reads");
  showWhere($("worker-where"), where.text, where.outside);
}

export function setUpWorkers({ onChange }) {
  const reload = async () => { await loadFactory(); onChange(); };
  editor = setUpEditor($("worker-dialog"), {
    async onSave() {
      await api.saveWorker({
        id: editing?.id,
        name: $("worker-name").value,
        instructions: $("worker-instructions").value,
        model: $("worker-model").value,
        temperature: Number($("worker-temperature").value),
      });
      await reload();
    },
    async onDelete() {
      if (!await confirmDelete(`Delete ${editing.name}?`, "Its instructions will be lost. Past jobs keep their results.")) return false;
      await api.deleteWorker(editing.id);
      await reload();
    },
  });
  $("worker-temperature").addEventListener("input", showTemperature);
  $("worker-model").addEventListener("change", showWorkerWhere);
  $("new-worker").addEventListener("click", () => open(null));
}
