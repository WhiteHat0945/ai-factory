// TableRenderer: a Markdown table that scrolls sideways by itself when it is wider than the chat.

import { wrap } from "./markdown.js";

const el = (name, className) => Object.assign(document.createElement(name), { className: className ?? "" });
const cells = (row) => row.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((cell) => cell.trim().replaceAll("\\|", "|"));

export const TableRenderer = {
  draw(block) {
    const [head, divider, ...rows] = block.text.split("\n").map(cells);
    const sides = divider.map((mark) => (/^:-+:$/.test(mark) ? "center" : /^-+:$/.test(mark) ? "right" : null));
    const box = el("div", "table-box");
    box.tabIndex = 0;
    box.role = "region";
    box.ariaLabel = "Table";
    const table = el("table");
    const row = (name, texts) => {
      const line = el("tr");
      // Every row gets as many cells as the head, whatever the answer says.
      line.append(...head.map((_, index) => {
        const cell = wrap(name, texts[index] ?? "");
        if (sides[index]) cell.dataset.side = sides[index];
        if (name === "th") cell.scope = "col";
        return cell;
      }));
      return line;
    };
    const top = el("thead");
    const body = el("tbody");
    top.append(row("th", head));
    body.append(...rows.map((texts) => row("td", texts)));
    table.append(top, body);
    box.append(table);
    return box;
  },
};
