const form = document.getElementById("search-form");
const promptEl = document.getElementById("prompt");
const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const metaEl = document.getElementById("meta");
const errorEl = document.getElementById("error");
const emptyEl = document.getElementById("empty");
const gridEl = document.getElementById("grid");

let health = { giphy_configured: false, llm_configured: false };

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
  statusEl.hidden = false;
  if (!health.giphy_configured) {
    statusEl.classList.add("warn");
    statusEl.textContent =
      "还没配置 GIPHY_API_KEY，暂时搜不了图。复制 .env.example 为 .env，到 https://developers.giphy.com/dashboard/ 免费申请后填进去，再重启服务。";
  } else if (health.llm_configured) {
    statusEl.classList.remove("warn");
    statusEl.textContent = `关键词增强已开启（${health.llm_model}）。没有配置时会自动改用内置词典。`;
  } else {
    statusEl.classList.remove("warn");
    statusEl.textContent = "未配置大模型 key，将用内置词典把心情转成搜索词。配上 DeepSeek 等兼容接口后，关键词会更准。";
  }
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
  metaEl.hidden = false;
  metaEl.innerHTML = `<div><strong>${sourceLabel}</strong> · 共 ${data.results.length} 张</div><div class="queries">${tags}</div>`;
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
    card.innerHTML = `
      <img class="thumb" alt="${escapeHtml(title)}" src="${escapeHtml(item.preview_url || item.url)}" loading="lazy" />
      <div class="body">
        <p class="title">${escapeHtml(title)}</p>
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

function fileName(item) {
  const base = (item.title || "meme").replace(/[^\w\u4e00-\u9fff-]+/g, "_").replace(/^_+|_+$/g, "");
  return `${base || "meme"}.gif`;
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
  showError("");
  emptyEl.hidden = true;
  metaEl.hidden = true;
  renderSkeletons();
  submitBtn.disabled = true;
  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      gridEl.innerHTML = "";
      showError(data.detail || "搜索失败，请稍后重试。");
      return;
    }
    renderMeta(data);
    if (!data.results || data.results.length === 0) {
      gridEl.innerHTML = "";
      emptyEl.hidden = false;
      emptyEl.textContent = "这轮没有找到合适的图。换个说法再试试？比如把心情说得更具体一点。";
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
