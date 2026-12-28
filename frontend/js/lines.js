// The Lines settings, and the line editor: a name and an ordered list of workers.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate, fillSelect, setUpEditor, showNotice } from "./dom.js";
import { list, loadFactory, state, workerById } from "./state.js";

let editing = null;
let steps = []; // worker ids, in order
let editor;

export function drawLines() {
  $("line-list").replaceChildren(...state.lines.map((line) => {
    const { element, part } = copyTemplate("item-template");
    part("name").textContent = line.name;
    part("about").textContent = line.worker_ids.map(workerById).filter(Boolean).map((worker) => worker.name).join(", then ");
    part("open").addEventListener("click", () => openLine(line));
    return element;
  }));
  // Offer the built-in lines to a factory that doesn't have them all.
  $("starters").hidden = !state.missing.length;
  $("starters-text").textContent = `Built-in lines you don't have: ${list.format(state.missing)}.`;
}

function drawSteps(focus) {
  $("line-steps").hidden = steps.length === 0;
  $("line-steps").replaceChildren(...steps.map((id, index) => {
    const { element, part } = copyTemplate("step-template");
    const name = workerById(id)?.name ?? "Missing worker";
    part("name").textContent = `${index + 1}. ${name}`;
    const button = (key, label, disabled, change) => {
      part(key).setAttribute("aria-label", label);
      part(key).disabled = disabled;
      part(key).addEventListener("click", () => { change(); editor.markChanged(); });
    };
    const move = (to, key) => () => {
      steps.splice(to, 0, ...steps.splice(index, 1));
      drawSteps([to, key]);
    };
    button("up", `Move ${name} up`, index === 0, move(index - 1, "up"));
    button("down", `Move ${name} down`, index === steps.length - 1, move(index + 1, "down"));
    button("remove", `Remove ${name}`, false, () => {
      steps.splice(index, 1);
      drawSteps();
      $("line-add").focus();
    });
    return element;
  }));
  // Redrawing removes the pressed button, so put the keyboard back on its new place.
  if (focus) {
    const row = $("line-steps").children[focus[0]];
    const target = row.querySelector(`[data-${focus[1]}]`);
    (target.disabled ? row.querySelector("button:not(:disabled)") : target).focus();
  }
}

function openLine(line) {
  editing = line;
  steps = [...(line?.worker_ids ?? [])];
  $("line-dialog-title").textContent = line ? `Edit ${line.name}` : "New line";
  $("line-name").value = line?.name ?? "";
  fillSelect($("line-add"), state.workers.map((worker) => [worker.id, worker.name]));
  drawSteps();
  editor.open(Boolean(line));
}

export function setUpLines({ onChange }) {
  editor = setUpEditor($("line-dialog"), {
    async onSave() {
      if (!steps.length) throw new Error("Add at least one worker to this line.");
      await api.saveLine({ id: editing?.id, name: $("line-name").value, worker_ids: steps });
      await loadFactory();
      onChange();
    },
    async onDelete() {
      if (!await confirmDelete(`Delete ${editing.name}?`, "Its workers stay, and past jobs keep their results.")) return false;
      await api.deleteLine(editing.id);
      await loadFactory();
      onChange();
    },
  });
  $("new-line").addEventListener("click", () => openLine(null));
  $("add-starters").addEventListener("click", async (event) => {
    event.currentTarget.disabled = true;
    try {
      const added = await api.addStarters();
      await loadFactory();
      onChange();
      $("starters-done").textContent = `Added ${list.format(added.map((line) => line.name))}.`;
      $("line-list").querySelector("button").focus();
    } catch (problem) {
      showNotice(problem);
    } finally {
      $("add-starters").disabled = false;
    }
  });
  $("line-add-button").addEventListener("click", () => {
    if (!$("line-add").value) return;
    steps.push($("line-add").value);
    drawSteps();
    editor.markChanged();
  });
}
