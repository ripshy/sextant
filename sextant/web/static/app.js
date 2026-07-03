const output = document.getElementById("output");
const input = document.getElementById("cmdline");
const promptLabel = document.getElementById("promptLabel");
const themeToggle = document.getElementById("themeToggle");

let busy = false;

// ---- rendering helpers -----------------------------------------------------

function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function inline(s) {
  s = escapeHtml(s);
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/_(.+?)_/g, "<em>$1</em>");
  s = s.replace(/(^|[^*])\*([^*\s][^*]*?)\*(?!\*)/g, "$1<em>$2</em>");
  s = s.replace(/\b(BULLISH)\b/g, '<span class="verdict-bullish">$1</span>');
  s = s.replace(/\b(NEUTRAL)\b/g, '<span class="verdict-neutral">$1</span>');
  s = s.replace(/\b(BEARISH)\b/g, '<span class="verdict-bearish">$1</span>');
  return s;
}

function renderMarkdown(md) {
  const lines = md.split("\n");
  let html = "";
  let inList = false;
  const closeList = () => { if (inList) { html += "</ul>"; inList = false; } };
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed === "") { closeList(); continue; }
    if (trimmed === "---") { closeList(); html += "<hr>"; continue; }
    if (trimmed.startsWith("### ")) { closeList(); html += `<h3>${inline(trimmed.slice(4))}</h3>`; continue; }
    if (trimmed.startsWith("## ")) { closeList(); html += `<h2>${inline(trimmed.slice(3))}</h2>`; continue; }
    if (trimmed.startsWith("# ")) { closeList(); html += `<h1>${inline(trimmed.slice(2))}</h1>`; continue; }
    if (trimmed.startsWith("- ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      const nested = /^\s{2,}/.test(line);
      html += `<li${nested ? ' style="margin-left:1.2em"' : ""}>${inline(trimmed.slice(2))}</li>`;
      continue;
    }
    closeList();
    html += `<p>${inline(trimmed)}</p>`;
  }
  closeList();
  return html;
}

function appendLine(text, cls) {
  const div = document.createElement("div");
  div.className = "line" + (cls ? " " + cls : "");
  div.textContent = text;
  output.appendChild(div);
  output.scrollTop = output.scrollHeight;
  return div;
}

function appendHTML(html, cls) {
  const div = document.createElement("div");
  if (cls) div.className = cls;
  div.innerHTML = html;
  output.appendChild(div);
  output.scrollTop = output.scrollHeight;
  return div;
}

function verdictClass(v) {
  return v === "bullish" ? "verdict-bullish" : v === "bearish" ? "verdict-bearish" : "verdict-neutral";
}

// ---- command parsing --------------------------------------------------------

function tokenize(s) {
  const tokens = [];
  const re = /"([^"]*)"|'([^']*)'|(\S+)/g;
  let m;
  while ((m = re.exec(s)) !== null) {
    tokens.push(m[1] !== undefined ? m[1] : m[2] !== undefined ? m[2] : m[3]);
  }
  return tokens;
}

function parseRunCommand(raw) {
  const tokens = tokenize(raw);
  const opts = { ticker: tokens[0].toUpperCase(), thesis: "", model: null, lead_model: null };
  for (let i = 1; i < tokens.length; i++) {
    if (tokens[i] === "--thesis") opts.thesis = tokens[++i] || "";
    else if (tokens[i] === "--model") opts.model = tokens[++i] || null;
    else if (tokens[i] === "--lead-model") opts.lead_model = tokens[++i] || null;
  }
  return opts;
}

// ---- desk run over websocket -------------------------------------------------

function runTicker(opts) {
  if (busy) { appendLine("(a run is already in progress — please wait for it to finish)", "dim"); return; }
  busy = true;
  promptLabel.textContent = "sextant*>";
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/run`);

  ws.onopen = () => ws.send(JSON.stringify(opts));
  ws.onmessage = (ev) => handleMessage(JSON.parse(ev.data));
  ws.onerror = () => appendLine("connection error", "err");
  ws.onclose = () => {
    busy = false;
    promptLabel.textContent = "sextant>";
    input.focus();
  };
}

function handleMessage(msg) {
  switch (msg.type) {
    case "fetch_start":
      appendLine(`[${msg.ticker}] pulling price history, fundamentals, and news...`, "dim");
      break;
    case "fetch_done":
      appendLine(`[${msg.ticker}] data ready — ${msg.company_name}`, "dim");
      break;
    case "analysts_start":
      appendLine(`desk convening — ${msg.names.join(", ")}`, "dim");
      break;
    case "analyst_done": {
      const row = document.createElement("div");
      row.className = "analyst-row";
      row.innerHTML =
        `<span class="badge ${verdictClass(msg.verdict)}">${msg.emoji} ${msg.name}</span>` +
        `<span class="conv">${msg.verdict.toUpperCase()} (${msg.conviction}/5)</span>`;
      output.appendChild(row);
      output.scrollTop = output.scrollHeight;
      break;
    }
    case "lead_start":
      appendLine("lead synthesizing...", "dim");
      break;
    case "lead_done":
      appendHTML(
        `<div class="line"><span class="${verdictClass(msg.verdict)}" style="font-weight:700">` +
        `${msg.emoji} ${msg.verdict.toUpperCase()} (${msg.conviction}/5)</span> — ${escapeHtml(msg.one_liner)}</div>`
      );
      break;
    case "report":
      appendHTML(renderMarkdown(msg.content), "report");
      appendLine(`saved -> ${msg.path}`, "dim");
      break;
    case "error":
      appendLine(`error: ${msg.text}`, "err");
      break;
    case "done":
      appendLine("");
      break;
  }
}

// ---- reports browsing (ls-style blotter) -------------------------------------

function padRight(s, n) {
  s = String(s == null ? "" : s);
  return s.length >= n ? s.slice(0, n) : s + " ".repeat(n - s.length);
}

function shortModel(m) {
  return m ? m.replace(/^claude-/, "") : "—";
}

async function fetchReports() {
  const res = await fetch("/api/reports");
  return res.json();
}

async function showReports(filterTicker) {
  let files = await fetchReports();
  if (filterTicker) {
    const f = filterTicker.toUpperCase();
    files = files.filter((r) => (r.ticker || "").toUpperCase() === f);
  }
  if (!files.length) { appendLine("(no saved reports match)", "dim"); return; }

  const div = document.createElement("div");
  div.className = "reports-list";
  const header = document.createElement("div");
  header.className = "line dim";
  header.textContent = `  ${padRight("TICKER", 8)}${padRight("VERDICT", 15)}${padRight("CONV", 6)}${padRight("DATE", 23)}MODEL`;
  div.appendChild(header);

  files.forEach((r) => {
    const row = document.createElement("div");
    row.className = "line item";
    const tickerCol = padRight(r.ticker || "?", 8);
    const verdictPlain = r.verdict ? `${r.emoji || ""} ${r.verdict.toUpperCase()}` : "—";
    const verdictCol = padRight(verdictPlain, 15);
    const convCol = padRight(r.conviction ? `${r.conviction}/5` : "—", 6);
    const dateCol = padRight(r.date || "—", 23);
    const cls = r.verdict ? verdictClass(r.verdict) : "dim";
    row.innerHTML =
      `  <span>${escapeHtml(tickerCol)}</span>` +
      `<span class="${cls}">${escapeHtml(verdictCol)}</span>` +
      `<span class="conv">${escapeHtml(convCol)}</span>` +
      `<span class="dim">${escapeHtml(dateCol)}${escapeHtml(shortModel(r.model))}</span>`;
    row.onclick = () => openReport(r.name);
    div.appendChild(row);
  });
  output.appendChild(div);
  appendLine("(click a row, or: open <ticker|filename>)", "dim");
  output.scrollTop = output.scrollHeight;
}

async function openReport(name) {
  appendLine(`open ${name}`, "cmd");
  const res = await fetch(`/api/reports/${encodeURIComponent(name)}`);
  if (!res.ok) { appendLine("not found", "err"); return; }
  appendHTML(renderMarkdown(await res.text()), "report");
}

async function openByTickerOrName(arg) {
  if (arg.toLowerCase().endsWith(".md")) return openReport(arg);
  const files = await fetchReports();
  const match = files.find((r) => (r.ticker || "").toUpperCase() === arg.toUpperCase());
  if (!match) { appendLine(`no saved report found for ${arg.toUpperCase()}`, "err"); return; }
  return openReport(match.name);
}

// ---- help / boot --------------------------------------------------------------

function printHelp() {
  [
    "commands:",
    '  <TICKER>                            run the desk on a ticker, e.g. AAPL',
    '  <TICKER> --thesis "..."             feed a thesis/context note to every analyst',
    "  <TICKER> --model haiku|sonnet|opus  override the analyst model (default: haiku)",
    "  <TICKER> --lead-model ...           override just the lead synthesis model",
    "  reports [TICKER]                     list saved reports (optionally filtered to one ticker)",
    "  open <ticker|filename>                view a saved report — ticker opens the latest one",
    "  clear                                 clear the screen",
    "  help                                  show this again",
  ].forEach((l) => appendLine(l, "dim"));
}

function printBanner() {
  appendHTML('<div class="banner">S E X T A N T</div>');
  appendLine("a six-analyst research desk — Fundamentals · Technicals · Sentiment · Macro · Risk · Quant", "tagline");
  appendLine("type a ticker to run the desk (e.g. AAPL), or 'help' for commands.", "dim");
  appendLine("");
}

// ---- wiring --------------------------------------------------------------------

input.addEventListener("keydown", (e) => {
  if (e.key !== "Enter") return;
  const raw = input.value;
  if (!raw.trim()) return;
  appendLine(raw, "cmd");
  input.value = "";

  const tokens = tokenize(raw.trim());
  const head = (tokens[0] || "").toLowerCase();

  if (head === "help") return printHelp();
  if (head === "clear") { output.innerHTML = ""; return; }
  if (head === "reports") return showReports(tokens[1]);
  if (head === "open") return tokens[1] ? openByTickerOrName(tokens[1]) : appendLine("usage: open <ticker|filename>", "dim");

  runTicker(parseRunCommand(raw.trim()));
});

document.querySelector(".term").addEventListener("click", () => input.focus());

let theme = localStorage.getItem("sextant-theme") || "green";
document.body.setAttribute("data-theme", theme);
themeToggle.addEventListener("click", () => {
  theme = theme === "amber" ? "green" : "amber";
  document.body.setAttribute("data-theme", theme);
  localStorage.setItem("sextant-theme", theme);
});

printBanner();
input.focus();
