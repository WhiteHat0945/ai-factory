// MarkdownRenderer: headings, lists, checklists, quotes and links. Tables, code and drafts have
// components of their own, see render.js. Everything becomes page elements directly and never
// HTML text, so nothing in an answer can run, and nothing is loaded from the internet by it.

const el = (name, className) => {
  const element = document.createElement(name);
  if (className) element.className = className;
  return element;
};

// ---- Inside a line ----

const INLINE = new RegExp([
  /(`+)([^`]|[^`][\s\S]*?[^`])\1(?!`)/, // 1, 2: code
  /\*\*(?=\S)([\s\S]*?\S)\*\*/, // 3: bold
  /(?<![\w_])__(?=\S)([\s\S]*?\S)__(?!\w)/, // 4: bold
  /~~(?=\S)([\s\S]*?\S)~~/, // 5: crossed out
  /(?<![\w*])\*(?=[^\s*])([^*]*?[^\s*])\*(?![\w*])/, // 6: italics
  /(?<![\w_])_(?=[^\s_])([^_]*?[^\s_])_(?![\w_])/, // 7: italics
  /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/, // 8, 9: a named link
  /(https?:\/\/[^\s<>"'`]*[^\s<>"'`.,;:!?)\]}*_])/, // 10: a bare link
  /\$\$?(?=\S)([^$\n]*(?:\\[a-z]|[=^])[^$\n]*?)(?<=\S)\$\$?(?!\d)|\\\((.+?)\\\)|\\\[([\s\S]+?)\\\]/, // 11 to 13: LaTeX
  /!\[([^\]\n]*)\]\((https?:\/\/[^\s)]+)\)/, // 14, 15: a picture elsewhere, shown as a link
].map((part) => part.source).join("|"), "g");

function link(address, words) {
  const element = el("a", "link");
  element.href = address;
  element.target = "_blank";
  element.rel = "noopener noreferrer";
  element.append(...words);
  return element;
}

// Small models like to write sums in LaTeX. Say the same in ordinary signs.
const SIGNS = {
  times: "×", cdot: "·", div: "÷", pm: "±", leq: "≤", le: "≤", geq: "≥", ge: "≥", neq: "≠", ne: "≠", approx: "≈",
  pi: "π", infty: "∞", rightarrow: "→", to: "→", degree: "°", circ: "°", alpha: "α", beta: "β", theta: "θ", Delta: "Δ",
};
const RAISED = { 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹", "-": "⁻", n: "ⁿ" };

function plainSum(text) {
  return text
    .replace(/\\(?:text|mathrm|mathbf|boxed)\{([^{}]*)\}/g, "$1")
    .replace(/\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}/g, (_, top, low) => [top, low].map((p) => (/^[\w.]+$/.test(p) ? p : `(${p})`)).join("/"))
    .replace(/\\sqrt\{([^{}]*)\}/g, (_, inside) => (/^[\w.]+$/.test(inside) ? `√${inside}` : `√(${inside})`))
    .replace(/\^(?:\{([-\dn]+)\}|(-?[\dn]))/g, (_, many, one) => [...(many ?? one)].map((c) => RAISED[c]).join(""))
    .replace(/\\([A-Za-z]+)/g, (whole, name) => SIGNS[name] ?? (["left", "right", "quad"].includes(name) ? "" : name))
    .replace(/\\([%$&#_{}])/g, "$1").replace(/\\[,;:! ]/g, " ").replace(/ {2,}/g, " ").trim();
}

export function wrap(name, text) {
  const element = el(name);
  element.append(...inline(text));
  return element;
}

function inline(text) {
  const out = [];
  let at = 0;
  for (const found of text.matchAll(INLINE)) {
    if (found.index > at) out.push(text.slice(at, found.index));
    at = found.index + found[0].length;
    const [, , code, bold, bold2, gone, slanted, slanted2, name, address, bare, ...sums] = found;
    const sum = sums.slice(0, 3).find((part) => part !== undefined);
    if (code !== undefined) {
      const element = el("code");
      element.textContent = code.trim();
      out.push(element);
    } else if ((bold ?? bold2) !== undefined) out.push(wrap("strong", bold ?? bold2));
    else if (gone !== undefined) out.push(wrap("s", gone));
    else if ((slanted ?? slanted2) !== undefined) out.push(wrap("em", slanted ?? slanted2));
    else if (address) out.push(link(address, inline(name)));
    else if (bare) out.push(link(bare, [bare]));
    else if (sum !== undefined) out.push(plainSum(sum));
    else if (found[15]) out.push(link(found[15], [`Picture: ${found[14] || found[15]}`]));
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}

function lines(text) {
  return text.split("\n").flatMap((line, index) => (index ? [el("br"), ...inline(line)] : inline(line)));
}

// ---- Blocks ----

const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)([^`]*)$/;
const HEADING = /^ {0,3}(#{1,6})\s+(.+?)\s*#*$/;
const RULE = /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/;
const ITEM = /^(\s*)([-*+•]|\d{1,9}[.)])\s+(.*)$/;
const QUOTE = /^ {0,3}>\s?(.*)$/;
const DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

// Cut the text into blocks: {kind, text, ...}. Two texts that start the same give the same
// first blocks, so while an answer is written only its last block has to be drawn again.
export function blocksOf(text) {
  const rows = text.split("\n");
  const blocks = [];
  let at = 0;
  const plain = (row) => row !== undefined && row.trim() && !FENCE.test(row) && !HEADING.test(row)
    && !RULE.test(row) && !ITEM.test(row) && !QUOTE.test(row);
  while (at < rows.length) {
    const row = rows[at];
    const fence = row.match(FENCE);
    const heading = row.match(HEADING);
    const from = at;
    if (!row.trim()) { at += 1; continue; }
    if (fence) {
      at += 1;
      while (at < rows.length && !(rows[at].trim().startsWith(fence[1]) && !rows[at].trim().replaceAll(fence[1][0], ""))) at += 1;
      blocks.push({ kind: "code", language: fence[2], info: fence[3].trim(), closed: at < rows.length, text: rows.slice(from + 1, at).join("\n") });
      at += 1;
    } else if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
      at += 1;
    } else if (RULE.test(row)) {
      blocks.push({ kind: "rule", text: "" });
      at += 1;
    } else if (QUOTE.test(row)) {
      while (at < rows.length && (QUOTE.test(rows[at]) || plain(rows[at]))) at += 1;
      blocks.push({ kind: "quote", text: rows.slice(from, at).map((r) => r.match(QUOTE)?.[1] ?? r).join("\n") });
    } else if (ITEM.test(row)) {
      const indent = row.match(ITEM)[1].length;
      const ordered = /\d/.test(row.match(ITEM)[2]);
      at += 1;
      while (at < rows.length) {
        const item = rows[at].match(ITEM);
        if (item && item[1].length <= indent && /\d/.test(item[2]) !== ordered) break;
        if (!item && !rows[at].trim()) { // a gap only belongs to the list when the list goes on
          const next = rows.slice(at).find((r) => r.trim());
          if (next === undefined || !(ITEM.test(next) || /^\s{2,}/.test(next))) break;
        } else if (!item && !/^\s/.test(rows[at]) && !plain(rows[at])) break;
        else if (!item && !/^\s/.test(rows[at]) && !rows[at - 1].trim()) break;
        at += 1;
      }
      blocks.push({ kind: ordered ? "numbers" : "points", text: rows.slice(from, at).join("\n").replace(/(\n\s*)+$/, "") });
    } else if (row.includes("|") && DIVIDER.test(rows[at + 1] ?? "") && rows[at + 1].includes("-")) {
      at += 2;
      while (at < rows.length && rows[at].includes("|")) at += 1;
      blocks.push({ kind: "table", text: rows.slice(from, at).join("\n") });
    } else {
      while (plain(rows[at])) {
        at += 1;
        if (rows[at]?.includes("|") && DIVIDER.test(rows[at + 1] ?? "")) break;
      }
      if (at === from) at += 1;
      blocks.push({ kind: "text", text: rows.slice(from, at).join("\n") });
    }
  }
  return blocks;
}

function list(block) {
  const element = el(block.kind === "numbers" ? "ol" : "ul");
  const items = [];
  const rows = block.text.split("\n");
  const indent = rows[0].match(ITEM)[1].length;
  for (const row of rows) {
    const item = row.match(ITEM);
    if (item && item[1].length <= indent) items.push({ mark: item[2], rows: [item[3]], cut: item[0].length - item[3].length });
    else items.at(-1).rows.push(row.slice(Math.min(row.length - row.trimStart().length, items.at(-1).cut)));
  }
  if (block.kind === "numbers") element.start = parseInt(items[0].mark, 10);
  element.append(...items.map((item) => {
    const entry = el("li");
    const box = item.rows[0].match(/^\[([ xX])\]\s+/);
    if (box) {
      const done = box[1] !== " ";
      item.rows[0] = item.rows[0].slice(box[0].length);
      entry.className = "check";
      entry.dataset.done = done;
      const mark = el("span", "sr-only");
      mark.textContent = done ? "Done: " : "To do: ";
      entry.append(mark);
    }
    const inside = blocksOf(item.rows.join("\n"));
    entry.append(...inside.flatMap((part, index) => (index === 0 && part.kind === "text" ? lines(part.text) : [draw(part)])));
    return entry;
  }));
  return element;
}

// The components that render.js adds, by kind of block.
export const components = {};

export function draw(block) {
  if (components[block.kind]) return components[block.kind].draw(block);
  if (block.kind === "heading") return wrap(`h${Math.min(6, block.level + 2)}`, block.text);
  if (block.kind === "rule") return el("hr");
  if (block.kind === "points" || block.kind === "numbers") return list(block);
  if (block.kind === "quote") {
    const element = el("blockquote");
    element.append(...blocksOf(block.text).map(draw));
    return element;
  }
  const element = el("p");
  element.append(...lines(block.text));
  return element;
}
