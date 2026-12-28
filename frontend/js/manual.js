// The manual. Its text is frontend/manual.md, which GitHub shows too, so there is only one to keep right.

import { $, copyTemplate } from "./dom.js";
import { blocksOf, draw } from "./markdown.js";
import "./render.js"; // knows how to show the tables

let loaded = false;

export async function showManual() {
  if (loaded) return;
  const answer = await fetch("manual.md");
  if (!answer.ok) throw new Error("The manual couldn't be opened. Close the app and open it again.");
  const [start, ...parts] = (await answer.text()).split(/^## /m);
  $("manual-start").replaceChildren(...blocksOf(start.replace(/^# .*\n/, "")).map(draw));
  $("manual-parts").replaceChildren(...parts.map((text) => {
    const { element, part } = copyTemplate("manual-template");
    const end = text.indexOf("\n");
    part("title").textContent = text.slice(0, end);
    part("text").append(...blocksOf(text.slice(end)).map(draw));
    return element;
  }));
  loaded = true;
}
