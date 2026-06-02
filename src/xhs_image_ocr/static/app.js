const form = document.querySelector("#extract-form");
const statusEl = document.querySelector("#status");
const resultsEl = document.querySelector("#results");
const submitBtn = document.querySelector("#submit");
const copyBtn = document.querySelector("#copy-all");
const cleanAllBtn = document.querySelector("#clean-all");
const progressBar = document.querySelector("#progress-bar");
const cleanForm = document.querySelector("#clean-form");
const cleanInput = document.querySelector("#clean-input");
const cleanSubmitBtn = document.querySelector("#clean-submit");
const copyCleanBtn = document.querySelector("#copy-clean");
const cleanStatusEl = document.querySelector("#clean-status");
const cleanOutputEl = document.querySelector("#clean-output");

let combinedText = "";
let cleanedText = "";
let pollTimer = null;

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  statusEl.textContent = "处理中...";
  submitBtn.disabled = true;
  copyBtn.disabled = true;
  cleanAllBtn.disabled = true;
  progressBar.style.width = "1%";
  resultsEl.innerHTML = "";
  combinedText = "";
  if (pollTimer) {
    clearTimeout(pollTimer);
  }

  const formData = new FormData(form);
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "提取失败");
    }
    pollJob(data.job_id);
  } catch (error) {
    statusEl.textContent = error.message === "Failed to fetch"
      ? "连接本地服务失败，请刷新页面或重启服务后重试。"
      : error.message;
    submitBtn.disabled = false;
  }
});

copyBtn.addEventListener("click", async () => {
  if (!combinedText) return;
  await navigator.clipboard.writeText(combinedText);
  statusEl.textContent = "已复制全部文字。";
});

cleanAllBtn.addEventListener("click", async () => {
  if (!combinedText) return;
  cleanAllBtn.disabled = true;
  statusEl.textContent = "正在清洗...";
  try {
    const text = await cleanText(combinedText);
    renderCleanedResult(text);
    statusEl.textContent = "清洗完成。";
  } catch (error) {
    statusEl.textContent = error.message || "清洗失败";
  } finally {
    cleanAllBtn.disabled = !combinedText;
  }
});

cleanForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const source = cleanInput.value.trim();
  if (!source) {
    cleanStatusEl.textContent = "请粘贴文字。";
    return;
  }
  cleanSubmitBtn.disabled = true;
  copyCleanBtn.disabled = true;
  cleanStatusEl.textContent = "正在清洗...";
  try {
    cleanedText = await cleanText(source);
    cleanOutputEl.hidden = false;
    cleanOutputEl.textContent = cleanedText || "没有可保留的内容。";
    copyCleanBtn.disabled = !cleanedText;
    cleanStatusEl.textContent = "清洗完成。";
  } catch (error) {
    cleanStatusEl.textContent = error.message || "清洗失败";
  } finally {
    cleanSubmitBtn.disabled = false;
  }
});

copyCleanBtn.addEventListener("click", async () => {
  if (!cleanedText) return;
  await navigator.clipboard.writeText(cleanedText);
  cleanStatusEl.textContent = "已复制清洗结果。";
});

function renderResults(data, jobId = null) {
  const warnings = data.warnings || [];
  for (const warning of warnings) {
    const node = document.createElement("article");
    node.className = "result warning";
    node.textContent = warning;
    resultsEl.appendChild(node);
  }

  const items = data.items || [];
  const videos = data.videos || [];
  const posts = data.posts || [];
  combinedText = [
    ...posts.map((post) => post.text).filter(Boolean),
    ...items.map((item) => item.text).filter(Boolean),
    ...videos.map((item) => item.text).filter(Boolean),
  ].join("\n\n");
  copyBtn.disabled = !combinedText;
  cleanAllBtn.disabled = !combinedText;

  renderDownloads(data, jobId);

  posts.forEach((post, index) => {
    const node = document.createElement("article");
    node.className = "result";
    const title = document.createElement("h2");
    title.textContent = posts.length > 1 ? `帖子原文 ${index + 1}` : "帖子原文";
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = [post.author && `作者：${post.author}`, post.tags && `标签：${post.tags}`]
      .filter(Boolean)
      .join("  ");
    const pre = document.createElement("pre");
    pre.textContent = [post.title, post.description].filter(Boolean).join("\n\n") || "没有解析到原文。";
    node.append(title);
    if (meta.textContent) node.append(meta);
    node.append(pre);
    resultsEl.appendChild(node);
  });

  items.forEach((item, index) => {
    const node = document.createElement("article");
    node.className = "result";
    const title = document.createElement("h2");
    title.textContent = `图片 ${item.index || index + 1}`;
    const pre = document.createElement("pre");
    pre.textContent = item.text || "未识别到文字。";
    node.append(title, pre);
    resultsEl.appendChild(node);
  });

  videos.forEach((item, index) => {
    const node = document.createElement("article");
    node.className = "result";
    const title = document.createElement("h2");
    title.textContent = `视频 ${item.index || index + 1} 文字稿`;
    const pre = document.createElement("pre");
    pre.textContent = item.text || "未识别到语音文字。";
    node.append(title, pre);
    resultsEl.appendChild(node);
  });

  if (!items.length && !videos.length) {
    const node = document.createElement("article");
    node.className = "result";
    node.textContent = "没有识别到图片或视频文字稿。";
    resultsEl.appendChild(node);
  }
}

async function cleanText(text) {
  const formData = new FormData();
  formData.append("text", text);
  const response = await fetch("/api/clean", {
    method: "POST",
    body: formData,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "清洗失败");
  }
  return data.text || "";
}

function renderCleanedResult(text) {
  const existing = document.querySelector("#cleaned-result-card");
  if (existing) {
    existing.remove();
  }
  const node = document.createElement("article");
  node.className = "result";
  node.id = "cleaned-result-card";
  const title = document.createElement("h2");
  title.textContent = "轻度清洗结果";
  const actions = document.createElement("div");
  actions.className = "download-links";
  const copyLink = document.createElement("a");
  copyLink.href = "#";
  copyLink.textContent = "复制";
  copyLink.addEventListener("click", async (event) => {
    event.preventDefault();
    await navigator.clipboard.writeText(text);
    statusEl.textContent = "已复制清洗结果。";
  });
  actions.appendChild(copyLink);
  const pre = document.createElement("pre");
  pre.textContent = text || "没有可保留的内容。";
  node.append(title, actions, pre);
  resultsEl.prepend(node);
}

function renderDownloads(data, jobId) {
  const node = document.createElement("article");
  node.className = "result";
  const title = document.createElement("h2");
  title.textContent = "导出文件";
  const links = document.createElement("div");
  links.className = "download-links";
  const downloads = [
    ["Word", "docx", data.docx_path],
    ["TXT", "txt", data.txt_path],
    ["Markdown", "md", data.markdown_path],
    ["JSON", "json", data.json_path],
  ];
  for (const [label, kind, path] of downloads) {
    if (!path) continue;
    const link = document.createElement("a");
    link.textContent = label;
    link.href = jobId ? `/api/jobs/${jobId}/download/${kind}` : "#";
    link.title = path;
    if (!jobId) {
      link.addEventListener("click", (event) => event.preventDefault());
    }
    links.appendChild(link);
  }
  node.append(title, links);
  resultsEl.appendChild(node);
}

async function pollJob(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "任务查询失败");
    }

    progressBar.style.width = `${Math.max(1, data.progress || 0)}%`;
    statusEl.textContent = data.message || "处理中...";

    if (data.status === "completed") {
      progressBar.style.width = "100%";
      renderResults(data.result, jobId);
      statusEl.textContent = `完成，结果已保存到 ${data.result.markdown_path}`;
      submitBtn.disabled = false;
      return;
    }

    if (data.status === "failed") {
      progressBar.style.width = "100%";
      statusEl.textContent = data.error || "处理失败";
      submitBtn.disabled = false;
      return;
    }

    pollTimer = setTimeout(() => pollJob(jobId), 1200);
  } catch (error) {
    statusEl.textContent = error.message === "Failed to fetch"
      ? "连接本地服务失败，请刷新页面或重启服务后重试。"
      : error.message;
    submitBtn.disabled = false;
  }
}
