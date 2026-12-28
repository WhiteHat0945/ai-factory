// WelcomeScreen: asks for a name the first time, and the General settings where it can be changed.

import { api } from "./api.js";
import { $, toast } from "./dom.js";
import { state } from "./state.js";

let tell = () => {};

async function save(changes) {
  state.profile = await api.saveSettings(changes);
  drawProfile();
  tell();
}

export function drawProfile() {
  if (document.activeElement !== $("name")) $("name").value = state.profile.name;
}

// Closes at once, whether or not the answer could be kept, so nobody gets stuck here.
async function finish(name) {
  $("welcome").close();
  $("chat-text").focus({ preventScroll: true });
  await save({ ...(name === null ? {} : { name }), welcomed: true }).catch((problem) => toast(problem.message));
}

export function welcome() {
  $("welcome-name").value = state.profile.name;
  $("welcome").showModal();
}

export function setUpWelcome({ onChange }) {
  tell = onChange;
  $("welcome-form").addEventListener("submit", (event) => { event.preventDefault(); finish($("welcome-name").value); });
  $("welcome-skip").addEventListener("click", () => finish(null));
  $("welcome").addEventListener("cancel", (event) => { event.preventDefault(); finish(null); });
  $("name-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("name-message").textContent = "";
    $("name").blur();
    try {
      await save({ name: $("name").value });
      toast(state.profile.name ? `Saved. Hello, ${state.profile.name}` : "Saved. I won't use a name");
    } catch (problem) {
      $("name-message").textContent = problem.message;
    }
  });
  $("welcome-again").addEventListener("click", welcome);
}
