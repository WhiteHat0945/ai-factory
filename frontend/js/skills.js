// The Skills settings: upload a .txt or .md file, and read, change, download or delete it.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate, setUpEditor } from "./dom.js";
import { loadFactory, state } from "./state.js";

const number = new Intl.NumberFormat();
const kinds = { txt: "Text file", md: "Markdown file" };

let editing = null;
let editor;

function say(text, wrong = false) {
  $("skill-message").textContent = text;
  $("skill-message").classList.toggle("text-fault", wrong);
}

export function drawSkills() {
  $("skill-list").replaceChildren(...state.skills.map((skill) => {
    const { element, part } = copyTemplate("item-template");
    part("name").textContent = skill.name;
    part("about").textContent = `${kinds[skill.type]} (.${skill.type}), ${number.format(skill.letters)} letters`;
    part("open").addEventListener("click", () => open(skill.id));
    return element;
  }));
}

async function open(id) {
  try {
    editing = await api.skill(id);
  } catch (problem) {
    return say(problem.message, true);
  }
  say("");
  $("skill-name").value = editing.name;
  $("skill-text").value = editing.text;
  $("skill-download").href = api.skillFile(id);
  editor.open(true);
}

// Checked here first, so a wrong file is refused before anything is sent. The backend
// checks again, and it decides.
export function problemWithFile(file, limit) {
  if (!/\.(txt|md)$/i.test(file.name)) return `${file.name} can't be used. Only .txt and .md files can.`;
  if (!file.size) return `${file.name} is empty.`;
  if (file.size > limit) return `${file.name} is too big. The limit is ${limit >= 1e6 ? `${limit / 1e6} MB` : `${limit / 1e3} KB`}.`;
  return null;
}

export function setUpSkills({ onChange }) {
  const reload = async () => { await loadFactory(); onChange(); };
  $("skill-upload").addEventListener("click", () => $("skill-input").click());
  $("skill-input").addEventListener("change", async () => {
    const [file] = $("skill-input").files;
    $("skill-input").value = ""; // so that the same file can be picked again
    if (!file) return;
    const problem = problemWithFile(file, 64000);
    if (problem) return say(problem, true);
    say("");
    $("skill-upload").disabled = true;
    $("skill-bar").value = 0;
    $("skill-progress").hidden = false;
    try {
      const { answer } = api.uploadSkill(file, (percent) => { $("skill-bar").value = percent; });
      const skill = await answer;
      await reload();
      say(`${skill.name} is saved.`);
    } catch (error) {
      say(error.message, true);
    } finally {
      $("skill-progress").hidden = true;
      $("skill-upload").disabled = false;
    }
  });
  editor = setUpEditor($("skill-dialog"), {
    async onSave() {
      await api.saveSkill({ id: editing.id, name: $("skill-name").value, text: $("skill-text").value });
      await reload();
      say("Saved.");
    },
    async onDelete() {
      if (!await confirmDelete(`Delete ${editing.name}?`, "Chats that used it stay as they are.")) return false;
      await api.deleteSkill(editing.id);
      await reload();
      say("Deleted.");
    },
  });
}
