// Colors for source code. It works line by line and remembers only whether a comment or a long
// string is still open, so while an answer is written just its new lines are looked at.
// It colors well-known shapes and doesn't understand the code. An unknown language stays plain.

const words = (text) => new Set(text.split(" "));
const C_LIKE = "break case catch class const continue default do else enum extends final finally for if implements import interface new null private protected public return static super switch this throw try void while true false";

const LANGUAGES = {
  python: { words: words("and as assert async await break class continue def del elif else except False finally for from global if import in is lambda match None nonlocal not or pass raise return self True try while with yield"), line: "#", long: ['"""', "'".repeat(3)] },
  javascript: { words: words(`${C_LIKE} async await delete export from function in instanceof let of typeof undefined var yield`), line: "//", block: ["/*", "*/"], long: ["`"] },
  typescript: { words: words(`${C_LIKE} abstract any as async await boolean declare delete export from function in instanceof keyof let namespace never number of readonly string type typeof undefined unknown var yield`), line: "//", block: ["/*", "*/"], long: ["`"] },
  java: { words: words(`${C_LIKE} abstract boolean byte char double float instanceof int long package record short synchronized throws var volatile`), line: "//", block: ["/*", "*/"] },
  kotlin: { words: words(`${C_LIKE} abstract as companion data fun in internal is lateinit object open override package sealed suspend typealias val var when`), line: "//", block: ["/*", "*/"] },
  c: { words: words(`${C_LIKE} auto bool char constexpr delete double extern float inline int long namespace nullptr operator short signed sizeof struct template typedef typename union unsigned using virtual volatile string var async await override get set foreach in out ref`), line: "//", block: ["/*", "*/"] },
  go: { words: words("break case chan const continue default defer else error false fallthrough for func go if import interface int map nil package range return select string struct switch true type var bool byte"), line: "//", block: ["/*", "*/"], long: ["`"] },
  rust: { words: words("as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while"), line: "//", block: ["/*", "*/"] },
  php: { words: words(`${C_LIKE} abstract array as echo elseif fn foreach function global isset namespace require trait use var`), line: "//", block: ["/*", "*/"] },
  swift: { words: words("as break case catch class continue default defer do else enum extension false for func guard if import in init inout is let nil override private protocol public return self static struct super switch throw throws true try var where while"), line: "//", block: ["/*", "*/"] },
  ruby: { words: words("and begin break case class def do else elsif end ensure false for if in module next nil not or require rescue return self super then true unless until when while yield"), line: "#" },
  shell: { words: words("case do done elif else esac exit export fi for function if in local read return set shift source sudo then until while cd echo apt npm pip git docker curl python python3 node"), line: "#" },
  sql: { words: words("add all alter and as asc between by case count create database default delete desc distinct drop else end exists foreign from group having in index inner insert into is join key left like limit not null on or order outer primary references right select set sum table then union unique update values view when where"), line: "--", block: ["/*", "*/"], anyCase: true },
  css: { words: words("important media supports import keyframes layer container from to"), block: ["/*", "*/"] },
  html: { words: words(""), block: ["<!--", "-->"], tags: true },
  json: { words: words("true false null") },
  yaml: { words: words("true false null yes no"), line: "#" },
};

const OTHER_NAMES = {
  py: "python", python3: "python", js: "javascript", jsx: "javascript", mjs: "javascript", node: "javascript", ts: "typescript", tsx: "typescript",
  kt: "kotlin", "c++": "c", cpp: "c", "c#": "c", cs: "c", csharp: "c", h: "c", golang: "go", rs: "rust", rb: "ruby", bash: "shell", sh: "shell",
  zsh: "shell", console: "shell", terminal: "shell", powershell: "shell", ps1: "shell", cmd: "shell", bat: "shell", xml: "html", svg: "html", vue: "html",
  scss: "css", less: "css", jsonc: "json", json5: "json", yml: "yaml", toml: "yaml", ini: "yaml", conf: "yaml", env: "yaml", dockerfile: "yaml",
  mysql: "sql", postgresql: "sql", sqlite: "sql", dart: "java", scala: "java",
};

const TITLES = {
  javascript: "JavaScript", typescript: "TypeScript", c: "C", go: "Go", php: "PHP", shell: "Terminal", sql: "SQL", css: "CSS", html: "HTML",
  json: "JSON", yaml: "YAML", "c++": "C++", cpp: "C++", "c#": "C#", cs: "C#", csharp: "C#", xml: "XML", svg: "SVG", toml: "TOML", ini: "INI", jsx: "JSX",
  tsx: "TSX", scss: "SCSS", dart: "Dart", scala: "Scala", vue: "Vue", dockerfile: "Dockerfile", powershell: "PowerShell",
};

export const languageOf = (name) => OTHER_NAMES[name.toLowerCase()] ?? name.toLowerCase();
export function titleOf(name) {
  const small = name.toLowerCase();
  if (!small || small === "text" || small === "plaintext" || small === "txt") return "Text";
  const language = languageOf(small);
  return TITLES[small] ?? TITLES[language] ?? (LANGUAGES[language] ? language[0].toUpperCase() + language.slice(1) : name);
}

const TOKEN = /("(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?)|(\b(?:0x[\da-fA-F]+|\d[\d_]*(?:\.\d+)?(?:e[+-]?\d+)?)\b)|([A-Za-z_$][\w$]*)/g;
const LONGEST = 2000; // a longer line stays plain, so that a strange one can't slow the page down

function piece(kind, text) {
  if (!kind) return document.createTextNode(text);
  const element = document.createElement("span");
  element.className = `tok-${kind}`;
  element.textContent = text;
  return element;
}

// Color one line. `open` is what the line before left open: the text that will close it, and its
// kind. Returns the pieces, and what this line leaves open.
export function colorLine(name, line, open = null) {
  const rules = LANGUAGES[languageOf(name)];
  if (!rules || line.length > LONGEST) return { pieces: [piece(null, line)], open };
  const out = [];
  let at = 0;
  const put = (kind, end) => { if (end > at) out.push(piece(kind, line.slice(at, end))); at = end; };
  if (open) {
    const end = line.indexOf(open.closes);
    if (end < 0) { put(open.kind, line.length); return { pieces: out, open }; }
    put(open.kind, end + open.closes.length);
  }
  const starts = [
    ...(rules.block ? [[rules.block[0], rules.block[1], "note"]] : []),
    ...(rules.long ?? []).map((mark) => [mark, mark, "text"]),
  ];
  while (at < line.length) {
    const rest = line.slice(at);
    const start = starts.find(([opens]) => rest.startsWith(opens));
    if (start) {
      const end = line.indexOf(start[1], at + start[0].length);
      if (end < 0) { put(start[2], line.length); return { pieces: out, open: { closes: start[1], kind: start[2] } }; }
      put(start[2], end + start[1].length);
      continue;
    }
    // In a shell or YAML, a # inside a word is no comment.
    if (rules.line && rest.startsWith(rules.line) && (rules.line !== "#" || !at || /\s/.test(line[at - 1]))) { put("note", line.length); break; }
    if (rules.tags) {
      const tag = rest.match(/^<\/?[\w:-]+|^\/?>/);
      if (tag) { put("word", at + tag[0].length); continue; }
    }
    TOKEN.lastIndex = at;
    const found = TOKEN.exec(line);
    if (found?.index !== at) { out.push(piece(null, line[at])); at += 1; continue; }
    const [whole, text, number, word] = found;
    const after = line.slice(at + whole.length);
    put(text ? (/^\s*:/.test(after) && languageOf(name) === "json" ? "name" : "text") : number ? "number"
      : rules.words.has(rules.anyCase ? word.toLowerCase() : word) ? "word" : /^\s*\(/.test(after) ? "name" : null, at + whole.length);
  }
  return { pieces: out, open: null };
}
