// Finds which words changed between two versions of a text.

const MOST_CELLS = 4_000_000; // keeps the comparison quick on a phone

// Returns [{ kind: "same" | "added" | "removed", text }], or null if it would take too long.
export function compareTexts(before, after) {
  for (const cut of [/(\s+)/, /(\n+)/]) { // word by word, or line by line for long texts
    const parts = compare(before.split(cut).filter(Boolean), after.split(cut).filter(Boolean));
    if (parts) return parts;
  }
  return null;
}

function compare(a, b) {
  // Most of a text usually stays, so skip what is the same at both ends.
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start += 1;
  let end = 0;
  while (end < a.length - start && end < b.length - start && a.at(-1 - end) === b.at(-1 - end)) end += 1;
  const x = a.slice(start, a.length - end);
  const y = b.slice(start, b.length - end);
  const width = y.length + 1;
  if ((x.length + 1) * width > MOST_CELLS) return null;

  // longest[i, j]: how many pieces x from i and y from j can still share, in order.
  const longest = new Uint16Array((x.length + 1) * width);
  for (let i = x.length - 1; i >= 0; i -= 1) {
    for (let j = y.length - 1; j >= 0; j -= 1) {
      longest[i * width + j] = x[i] === y[j]
        ? longest[(i + 1) * width + j + 1] + 1
        : Math.max(longest[(i + 1) * width + j], longest[i * width + j + 1]);
    }
  }

  const parts = [];
  const add = (kind, text) => {
    if (!text) return;
    if (parts.at(-1)?.kind === kind) parts.at(-1).text += text;
    else parts.push({ kind, text });
  };
  add("same", a.slice(0, start).join(""));
  let i = 0;
  let j = 0;
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) {
      add("same", x[i]);
      i += 1;
      j += 1;
    } else if (j >= y.length || (i < x.length && longest[(i + 1) * width + j] >= longest[i * width + j + 1])) {
      add("removed", x[i]);
      i += 1;
    } else {
      add("added", y[j]);
      j += 1;
    }
  }
  add("same", a.slice(a.length - end).join(""));
  return parts;
}
