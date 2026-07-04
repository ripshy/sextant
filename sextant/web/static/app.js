const output = document.getElementById("output");
const input = document.getElementById("cmdline");
const promptLabel = document.getElementById("promptLabel");
const themeToggle = document.getElementById("themeToggle");

let busy = false;
let currentList = [];   // last fetched/filtered reports list, newest-first
let currentIndex = -1;  // position of the currently-open report within currentList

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
      refreshCurrentList(msg.path);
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

async function refreshCurrentList(path) {
  currentList = await fetchReports();
  const name = path.split(/[\\/]/).pop();
  const idx = currentList.findIndex((r) => r.name === name);
  if (idx !== -1) currentIndex = idx;
}

async function showReports(filterTicker) {
  let files = await fetchReports();
  if (filterTicker) {
    const f = filterTicker.toUpperCase();
    files = files.filter((r) => (r.ticker || "").toUpperCase() === f);
  }
  currentList = files;
  currentIndex = -1;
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

async function openReport(name, { silent } = {}) {
  if (!silent) appendLine(`open ${name}`, "cmd");
  const res = await fetch(`/api/reports/${encodeURIComponent(name)}`);
  if (!res.ok) { appendLine("not found", "err"); return; }
  appendHTML(renderMarkdown(await res.text()), "report");
  if (!currentList.length) currentList = await fetchReports();
  const idx = currentList.findIndex((r) => r.name === name);
  if (idx !== -1) currentIndex = idx;
}

async function openByTickerOrName(arg) {
  if (arg.toLowerCase().endsWith(".md")) return openReport(arg);
  const files = await fetchReports();
  const match = files.find((r) => (r.ticker || "").toUpperCase() === arg.toUpperCase());
  if (!match) { appendLine(`no saved report found for ${arg.toUpperCase()}`, "err"); return; }
  return openReport(match.name);
}

// ---- quick history toggle (next/prev, arrow keys) ----------------------------

async function stepReport(delta) {
  if (!currentList.length) currentList = await fetchReports();
  if (!currentList.length) { appendLine("(no saved reports yet)", "dim"); return; }
  if (currentIndex === -1) currentIndex = 0;
  const newIndex = currentIndex + delta;
  if (newIndex < 0 || newIndex >= currentList.length) {
    appendLine("(no more saved reports in that direction)", "dim");
    return;
  }
  currentIndex = newIndex;
  const r = currentList[currentIndex];
  appendLine(`[${currentIndex + 1}/${currentList.length}] ${r.name}`, "dim");
  await openReport(r.name, { silent: true });
}

// ---- compare: side-by-side history for one ticker + AI trend read ------------

function shortDate(d) {
  if (!d) return "—";
  const m = d.match(/(\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2})/);
  return m ? `${m[2]}-${m[3]} ${m[4]}` : d;
}

function compareCell(a) {
  if (!a) return padRight("—", 12);
  const v = (a.verdict || "").toUpperCase().slice(0, 4);
  return padRight(`${a.emoji || ""} ${v} ${a.conviction ?? "?"}`, 12);
}

async function compareTicker(ticker, n) {
  appendLine(`compare ${ticker.toUpperCase()}`, "cmd");
  const res = await fetch(`/api/compare/${encodeURIComponent(ticker)}?n=${n || 5}`);
  if (!res.ok) { appendLine("compare failed", "err"); return; }
  const data = await res.json();
  const runs = data.runs || [];
  if (runs.length < 2) {
    appendLine(`(need at least 2 saved runs for ${ticker.toUpperCase()} to compare — found ${runs.length})`, "dim");
    return;
  }

  const labelW = 14;
  const div = document.createElement("div");
  div.className = "reports-list";

  const header = document.createElement("div");
  header.className = "line dim";
  header.textContent = padRight("", labelW) + runs.map((r) => padRight(shortDate(r.date), 12)).join("");
  div.appendChild(header);

  const leadRow = document.createElement("div");
  leadRow.className = "line";
  leadRow.innerHTML =
    escapeHtml(padRight("LEAD", labelW)) +
    runs.map((r) => `<span class="${verdictClass(r.verdict)}">${escapeHtml(compareCell(r))}</span>`).join("");
  div.appendChild(leadRow);

  ["Fundamentals", "Technicals", "Sentiment", "Macro", "Risk", "Quant"].forEach((name) => {
    const row = document.createElement("div");
    row.className = "line";
    row.innerHTML =
      escapeHtml(padRight(name, labelW)) +
      runs
        .map((r) => {
          const a = (r.analysts || {})[name];
          return `<span class="${a ? verdictClass(a.verdict) : "dim"}">${escapeHtml(compareCell(a))}</span>`;
        })
        .join("");
    div.appendChild(row);
  });

  output.appendChild(div);
  if (data.trend) {
    appendHTML(`<div class="trend">${escapeHtml(data.trend)}</div>`);
  } else if (data.trend_error) {
    appendLine(`(trend synthesis unavailable: ${data.trend_error})`, "err");
  }
  output.scrollTop = output.scrollHeight;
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
    "  next / n, prev / p                   step through the current reports list (or →/← with an empty prompt)",
    "  compare <TICKER> [n]                 side-by-side history for a ticker (default last 5) + an AI trend read",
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
  if (!input.value && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
    e.preventDefault();
    stepReport(e.key === "ArrowRight" ? 1 : -1);
    return;
  }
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
  if (head === "next" || head === "n") return stepReport(1);
  if (head === "prev" || head === "p") return stepReport(-1);
  if (head === "compare") {
    return tokens[1]
      ? compareTicker(tokens[1], tokens[2] ? parseInt(tokens[2], 10) : 5)
      : appendLine("usage: compare <ticker> [n]", "dim");
  }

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
