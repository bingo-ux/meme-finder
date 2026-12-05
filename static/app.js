const form = document.getElementById("search-form");
const promptEl = document.getElementById("prompt");
const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const notesEl = document.getElementById("status-notes");
const sourceListEl = document.getElementById("source-list");
const metaEl = document.getElementById("meta");
const errorEl = document.getElementById("error");
const emptyEl = document.getElementById("empty");
const gridEl = document.getElementById("grid");

let health = { giphy_configured: false, llm_configured: false, sources: [] };

function renderStatus(healthData) {
  const sources = healthData.sources || [];
  const ready = sources.filter((source) => source.available).map((source) => source.label);
  statusEl.hidden = false;
  statusEl.classList.remove("warn");
  let text = ready.length ? `当前可搜：${ready.join("、")}。` : "当前没有可用图源。";
  if (healthData.llm_configured) {
    text += ` 关键词增强已开启（${healthData.llm_model}）。`;
  } else {
    text += " 未配置大模型时，会用内置词典生成搜索词。";
  }
  statusEl.textContent = text;
  if (!ready.length) statusEl.classList.add("warn");
}

function renderSourceOptions(sources) {
  sourceListEl.innerHTML = "";
  const notes = [];
  for (const source of sources) {
    const label = document.createElement("label");
    label.className = "source-option" + (source.available ? "" : " disabled");
    const row = document.createElement("span");
    row.className = "source-name";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = "sources";
    input.value = source.id;
    input.checked = !!source.available;
    input.disabled = !source.available;
    row.appendChild(input);
    row.append(" " + source.label);
    label.appendChild(row);
    const hint = !source.available ? source.reason : source.note;
    if (hint) {
      const reason = document.createElement("span");
      reason.className = "reason";
      reason.textContent = hint;
      label.appendChild(reason);
    }
    if (!source.available && source.needs_config && source.reason) notes.push(source.reason);
    sourceListEl.appendChild(label);
  }
  if (notes.length) {
    notesEl.hidden = false;
    notesEl.innerHTML = notes.map((note) => `<li>${escapeHtml(note)}</li>`).join("");
  } else {
    notesEl.hidden = true;
    notesEl.innerHTML = "";
  }
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    health = await res.json();
  } catch {
    statusEl.hidden = false;
    statusEl.classList.add("warn");
    statusEl.textContent = "无法连接到本地服务，请确认已经运行 python run.py。";
    return;
  }
  renderStatus(health);
  renderSourceOptions(health.sources || []);
}

function showError(msg) {
  errorEl.hidden = !msg;
  errorEl.textContent = msg || "";
}

function toast(msg) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 1800);
}

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderMeta(data) {
  const sourceLabel = {
    llm: "大模型生成的搜索词",
    fallback: "内置词典生成的搜索词",
    llm_fallback: "大模型暂时不可用，已回退到内置词典",
  }[data.keyword_source] || "搜索词";
  const tags = (data.queries || [])
    .map((q) => `<span class="qtag">${escapeHtml(q)}</span>`)
    .join("");
  const warnings = (data.warnings || [])
    .map((warning) => `<div class="warn-line">${escapeHtml(warning.message || "")}</div>`)
    .join("");
  metaEl.hidden = false;
  metaEl.innerHTML = `<div><strong>${sourceLabel}</strong> · 共 ${data.results.length} 张</div><div class="queries">${tags}</div>${warnings}`;
}

function renderSkeletons() {
  gridEl.innerHTML = "";
  for (let i = 0; i < 8; i += 1) {
    const d = document.createElement("div");
    d.className = "skel";
    d.setAttribute("aria-hidden", "true");
    gridEl.appendChild(d);
  }
}

function renderResults(items) {
  gridEl.innerHTML = "";
  for (const item of items) {
    const card = document.createElement("article");
    card.className = "card";
    const title = item.title || "梗图";
    const sourceClass = String(item.source || "").replace(/[^a-z0-9_-]/gi, "");
    const badge = item.source_label
      ? `<span class="badge badge-${sourceClass}">${escapeHtml(item.source_label)}</span>`
      : "";
    const where = item.attribution ? `<p class="where">${escapeHtml(item.attribution)}</p>` : "";
    card.innerHTML = `
      <div class="media">
        <img class="thumb" alt="${escapeHtml(title)}" src="${escapeHtml(item.preview_url || item.url)}" loading="lazy" />
        ${badge}
      </div>
      <div class="body">
        <p class="title">${escapeHtml(title)}</p>
        ${where}
        <div class="actions">
          <button type="button" data-act="copy-img">复制图片</button>
          <button type="button" data-act="copy-url">复制链接</button>
          <button type="button" data-act="download">下载</button>
        </div>
      </div>
    `;
    card.querySelector('[data-act="copy-img"]').addEventListener("click", () => copyImage(item));
    card.querySelector('[data-act="copy-url"]').addEventListener("click", () => copyUrl(item));
    card.querySelector('[data-act="download"]').addEventListener("click", () => download(item));
    gridEl.appendChild(card);
  }
}

function fileExt(item) {
  const path = String(item.url || "").split("?")[0].split("#")[0];
  const match = path.match(/\.([a-zA-Z0-9]{2,5})$/);
  const ext = match ? match[1].toLowerCase() : "gif";
  return ["gif", "jpg", "jpeg", "png", "webp"].includes(ext) ? ext : "gif";
}

function fileName(item) {
  const base = (item.title || "meme").replace(/[^\w\u4e00-\u9fff-]+/g, "_").replace(/^_+|_+$/g, "");
  return `${base || "meme"}.${fileExt(item)}`;
}

function selectedSources() {
  const boxes = [...sourceListEl.querySelectorAll('input[type="checkbox"]')];
  if (!boxes.length) return null;
  return boxes.filter((box) => box.checked).map((box) => box.value);
}

function proxyUrl(item, asDownload) {
  const params = new URLSearchParams({ url: item.url });
  if (asDownload) params.set("filename", fileName(item));
  return `/api/download?${params.toString()}`;
}

async function copyUrl(item) {
  const url = item.page_url || item.url;
  try {
    await navigator.clipboard.writeText(url);
    toast("链接已复制");
  } catch {
    toast("复制失败，请手动复制");
  }
}

async function copyImage(item) {
  try {
    const res = await fetch(proxyUrl(item, false));
    if (!res.ok) throw new Error("fetch failed");
    const blob = await res.blob();
    const type = blob.type && blob.type.startsWith("image/") ? blob.type : "image/gif";
    if (navigator.clipboard && window.ClipboardItem) {
      await navigator.clipboard.write([new ClipboardItem({ [type]: blob })]);
      toast("图片已复制，可以直接粘贴");
      return;
    }
    throw new Error("clipboard image not supported");
  } catch {
    await copyUrl(item);
    toast("当前浏览器不支持复制图片，已改为复制链接");
  }
}

function download(item) {
  const a = document.createElement("a");
  a.href = proxyUrl(item, true);
  a.download = fileName(item);
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function search(prompt) {
  const sources = selectedSources();
  if (sources && sources.length === 0) {
    showError("请至少选择一个可用图源。");
    emptyEl.hidden = true;
    metaEl.hidden = true;
    gridEl.innerHTML = "";
    return;
  }
  showError("");
  emptyEl.hidden = true;
  metaEl.hidden = true;
  renderSkeletons();
  submitBtn.disabled = true;
  const body = { prompt };
  if (sources) body.sources = sources;
  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      gridEl.innerHTML = "";
      const detail = Array.isArray(data.detail) ? data.detail.map((item) => item.msg || item).join(" ") : data.detail;
      showError(detail || "搜索失败，请稍后重试。");
      return;
    }
    renderMeta(data);
    if (!data.results || data.results.length === 0) {
      gridEl.innerHTML = "";
      emptyEl.hidden = false;
      const warn = (data.warnings || []).map((warning) => warning.message).filter(Boolean).join(" ");
      emptyEl.textContent = warn
        ? `没有找到图。${warn}`
        : "这轮没有找到合适的图。换个说法再试试？比如把心情说得更具体一点。";
      return;
    }
    renderResults(data.results);
  } catch {
    gridEl.innerHTML = "";
    showError("网络好像断了，请确认本地服务还在运行。");
  } finally {
    submitBtn.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const prompt = promptEl.value.trim();
  if (prompt) search(prompt);
});

promptEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    promptEl.value = btn.dataset.prompt;
    search(btn.dataset.prompt);
  });
});

loadHealth().then(() => {
  const q = new URLSearchParams(location.search).get("q");
  if (q) {
    promptEl.value = q;
    search(q);
  }
});
