// CodeBlock: source code, commands and settings files in a panel of their own, with the
// language, a copy button and colors. Nothing in it is ever run.

import { copyTemplate, copyText } from "./dom.js";
import { colorLine, languageOf, titleOf } from "./highlight.js";

// The file's name, when the answer gives one: ```js app.js, title="app.js", or a first line
// that is a comment with nothing but a name.
export function fileName({ language, info = "", text }) {
  const named = info.match(/^(?:title|file(?:name)?)=["']?([\w./-]+)["']?$/)?.[1] ?? info.match(/^:?([\w./-]+\.\w{1,8})$/)?.[1];
  if (named) return named;
  return languageOf(language) === "shell" ? null
    : text.split("\n", 1)[0].match(/^\s*(?:#|\/\/|--|<!--|\/\*)\s*([\w-][\w./-]*\.[a-z]\w{0,7})\s*(?:-->|\*\/)?\s*$/)?.[1] ?? null;
}

// Commands are often shown with the $ of the terminal in front, which isn't part of them.
const forTerminal = (text) => (text.split("\n").some((line) => /^\$ /.test(line)) ? text.replace(/^\$ /gm, "") : text);

function isJson(text) {
  try { JSON.parse(text); return true; } catch { return false; }
}

export const CodeBlock = {
  draw(block) {
    const { element, part } = copyTemplate("code-template");
    const terminal = languageOf(block.language) === "shell";
    element.dataset.kind = terminal ? "terminal" : "code";
    part("copy").setAttribute("aria-label", terminal ? "Copy the commands" : "Copy the code");
    part("copy").addEventListener("click", (event) => {
      copyText(event.currentTarget, terminal ? forTerminal(element.block.text) : element.block.text);
    });
    element.lines = []; // {text, open, element}, to redraw only what is new
    CodeBlock.update(element, block);
    return element;
  },
  update(element, block) {
    element.block = block;
    const find = (name) => element.querySelector(`[data-${name}]`);
    const name = fileName(block);
    find("language").textContent = titleOf(block.language) === "Text" && !block.language ? "Code" : titleOf(block.language);
    find("file").textContent = name ?? "";
    const wrong = block.closed && languageOf(block.language) === "json" && !isJson(block.text);
    find("check").hidden = !wrong;
    const code = find("code");
    const rows = block.text.split("\n");
    const lines = element.lines;
    let same = 0;
    while (same < rows.length && same < lines.length && lines[same].text === rows[same]) same += 1;
    lines.splice(same).forEach((line) => line.element.remove());
    let open = lines.at(-1)?.open ?? null;
    code.append(...rows.slice(same).map((text, index) => {
      const colored = colorLine(block.language, text, open);
      open = colored.open;
      const row = document.createElement("span");
      row.append(...(same + index ? ["\n"] : []), ...colored.pieces);
      lines.push({ text, open, element: row });
      return row;
    }));
  },
};
