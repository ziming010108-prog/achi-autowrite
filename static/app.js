const form = document.querySelector("#fill-form");
const button = document.querySelector("#submit-button");
const message = document.querySelector("#message");
const summary = document.querySelector("#summary");
const health = document.querySelector("#health");
const lastRun = document.querySelector("#last-run");
const sourceInput = document.querySelector("#source-file");
const templateInput = document.querySelector("#template-file");
const sourceFileName = document.querySelector("#source-file-name");
const templateFileName = document.querySelector("#template-file-name");
const sourcePicker = document.querySelector("#source-picker");
const templatePicker = document.querySelector("#template-picker");
const sourceOpen = document.querySelector("#source-open");
const templateOpen = document.querySelector("#template-open");
const completedOpen = document.querySelector("#completed-open");
const MAX_SOURCE_FILES = 3;
let selectedSourceFiles = [];
let selectedSourceHandles = [];
let selectedSourcePaths = [];
let selectedTemplateFile = null;
let selectedTemplateHandle = null;
let selectedTemplatePath = "";
let completedFilePath = "";

setupFileInput(sourceInput, sourceFileName);
setupFileInput(templateInput, templateFileName);
setupFileSystemPickers();
setupDropZones();
setupOpenButtons();

fetch("/api/health")
  .then((res) => res.json())
  .then(() => {
    renderHealth("服务已连接");
  })
  .catch(() => {
    renderHealth("服务未连接");
  });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const sourceFiles = selectedSourceFiles.length ? selectedSourceFiles : [...(sourceInput.files || [])];
  const templateFile = selectedTemplateFile || (templateInput.files && templateInput.files[0]);
  console.log("提交表单:", { sourceFiles: sourceFiles.length, templateFile: templateFile?.name, selectedSourcePaths, selectedTemplatePath });
  if (!sourceFiles.length || !templateFile) {
    resetResult("请先选择参考资料和待填写资料。", true);
    return;
  }
  if (sourceFiles.length > MAX_SOURCE_FILES) {
    resetResult("参考资料一次最多选择 3 个文件。", true);
    return;
  }

  const hasRealPaths = selectedSourcePaths.length && selectedTemplatePath;
  const hasRealFiles = sourceFiles.some(isRealFile) && isRealFile(templateFile);
  console.log("文件状态:", { hasRealPaths, hasRealFiles });

  setLoading(true);
  updateSteps("source");
  resetResult("正在读取参考资料。");

  try {
    if (hasRealPaths) {
      const response = await fetch("/api/fill-paths", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sourcePaths: selectedSourcePaths,
          templatePath: selectedTemplatePath,
        }),
      });
      const payload = await parseJsonResponse(response);
      if (!response.ok) {
        throw new Error(payload.detail || "处理失败");
      }
      await renderResult(payload);
    } else if (hasRealFiles) {
      const formData = new FormData();
      sourceFiles.forEach((file) => {
        if (isRealFile(file)) {
          formData.append("source_files", file);
        }
      });
      if (isRealFile(templateFile)) {
        formData.append("template_file", templateFile);
      }
      const response = await fetch("/api/fill", {
        method: "POST",
        body: formData,
      });
      const payload = await parseJsonResponse(response);
      if (!response.ok) {
        throw new Error(payload.detail || "处理失败");
      }
      await renderResultWithoutWrite(payload);
    } else {
      resetResult("请点击「选择」按钮选择参考资料和待填写资料，或拖拽真实文件。", true);
    }
  } catch (error) {
    resetResult(error.message || "处理失败，请检查文件后重试。", true);
  } finally {
    setLoading(false);
  }
});

function setLoading(isLoading) {
  button.disabled = isLoading;
  button.textContent = isLoading ? "正在智能填写…" : "开始智能填写";
}

function setupFileInput(input, label) {
  input.addEventListener("change", () => {
    if (input === sourceInput) {
      selectedSourceFiles = [...(input.files || [])].filter(isSupportedSourceFile).slice(0, MAX_SOURCE_FILES);
      selectedSourceHandles = [];
      selectedSourcePaths = [];
      setInputFiles(sourceInput, selectedSourceFiles);
    }
    if (input === templateInput) {
      selectedTemplateFile = input.files && input.files[0];
      selectedTemplateHandle = null;
      selectedTemplatePath = "";
      completedFilePath = "";
    }
    renderFileName(input, label);
    updateFileCardState(input);
  });
}

function setupFileSystemPickers() {
  sourcePicker.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    resetResult("正在打开系统文件选择器，请在弹出的窗口中选择参考资料。");
    try {
      const payload = await postJson("/api/select-sources", {});
      const files = Array.isArray(payload.files) ? payload.files : [];
      if (!files.length) {
        resetResult("未选择参考资料。");
        return;
      }
      selectedSourcePaths = files.map((file) => file.path);
      selectedSourceFiles = files.map(fileInfoToPseudoFile);
      selectedSourceHandles = [];
      renderSourceFiles(selectedSourceFiles, sourceFileName);
      updateFileCardState(sourceInput);
      resetResult(`已选择 ${files.length} 个参考文件。`);
    } catch (error) {
      resetResult(error.message || "选择参考资料失败。", true);
    }
  });

  templatePicker.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    resetResult("正在打开系统文件选择器，请在弹出的窗口中选择待填写资料。");
    try {
      const payload = await postJson("/api/select-template", {});
      if (!payload.file) {
        resetResult("未选择待填写资料。");
        return;
      }
      selectedTemplatePath = payload.file.path;
      completedFilePath = "";
      selectedTemplateFile = fileInfoToPseudoFile(payload.file);
      selectedTemplateHandle = null;
      renderChosenFile(selectedTemplateFile, templateFileName, true);
      updateFileCardState(templateInput);
      resetResult("已选择待填写资料。");
    } catch (error) {
      resetResult(error.message || "选择待填写资料失败。", true);
    }
  });
}

function setupOpenButtons() {
  sourceOpen.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (!selectedSourcePaths.length) {
      resetResult("请先选择参考资料。", true);
      return;
    }
    for (const path of selectedSourcePaths) {
      await openRealFile(path);
    }
  });

  templateOpen.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (!selectedTemplatePath) {
      resetResult("请先选择待填写资料。", true);
      return;
    }
    await openRealFile(selectedTemplatePath);
  });

  completedOpen.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    const path = completedFilePath || selectedTemplatePath;
    if (!path) {
      resetResult("请先完成一次智能填写。", true);
      return;
    }
    await openRealFile(path);
  });
}

function setupDropZones() {
  document.querySelectorAll("[data-drop-zone]").forEach((zone) => {
    const input = document.querySelector(`#${zone.dataset.dropZone}`);
    zone.addEventListener("click", () => {
      if (input === sourceInput) {
        sourcePicker.click();
        return;
      }
      templatePicker.click();
    });
    zone.addEventListener("dragenter", (event) => {
      event.preventDefault();
      zone.classList.add("drag-over");
    });
    zone.addEventListener("dragover", (event) => {
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      zone.classList.add("drag-over");
    });
    zone.addEventListener("dragleave", (event) => {
      if (!zone.contains(event.relatedTarget)) {
        zone.classList.remove("drag-over");
      }
    });
    zone.addEventListener("drop", async (event) => {
      event.preventDefault();
      zone.classList.remove("drag-over");
      const isSource = input === sourceInput;
      try {
        const dropped = await getDroppedSupportedFiles(event, {
          source: isSource,
          maxFiles: isSource ? MAX_SOURCE_FILES : 1,
          writable: !isSource,
        });
        if (!dropped.length) {
          resetResult(isSource ? "请拖入 Word、PDF 或 Excel 参考资料。" : "请拖入 .docx 或 .xlsx 待填写资料。", true);
          return;
        }
        const files = dropped.map((item) => item.file);
        resetResult("正在准备拖拽文件。");
        const staged = await stageDraggedFiles(files, isSource ? "source" : "template");
        const stagedFiles = staged.files.map(fileInfoToPseudoFile);
        const paths = staged.paths;
        console.log("拖拽文件:", { isSource, files: files.length, paths, dropped });
        setInputFiles(input, files);
        if (isSource) {
          selectedSourceFiles = files;
          selectedSourceHandles = dropped.map((item) => item.handle).filter(Boolean);
          selectedSourcePaths = paths;
          resetResult(`已暂存 ${stagedFiles.length} 个参考文件，可打开查看并开始智能填写。`);
        } else {
          const file = files[0];
          selectedTemplateFile = file;
          selectedTemplateHandle = dropped[0].handle || null;
          selectedTemplatePath = paths[0] || "";
          completedFilePath = "";
          resetResult("已暂存待填写资料，可打开查看并开始智能填写。");
        }
        const label = input === sourceInput ? sourceFileName : templateFileName;
        const writable = input === templateInput && (selectedTemplateHandle || selectedTemplatePath);
        if (isSource) {
          renderSourceFiles(stagedFiles.length ? stagedFiles : files, label);
        } else {
          renderChosenFile(stagedFiles[0] || files[0], label, writable);
        }
        updateFileCardState(input);
      } catch (error) {
        resetResult(error.message || "拖拽文件准备失败。", true);
      }
    });
  });
}

function renderSourceFiles(files, label) {
  if (!files.length) {
    label.textContent = "尚未选择文件";
    const meta = label.nextElementSibling;
    if (meta) meta.textContent = "支持 Word / PDF / Excel，最多 3 个";
    label.classList.remove("has-file");
    return;
  }
  label.textContent = `已选择 ${files.length} 个参考文件`;
  const meta = label.nextElementSibling;
  if (meta) {
    meta.textContent = files.map((file) => file.name).join("、");
  }
  label.classList.add("has-file");
}

function renderChosenFile(file, label, writable) {
  label.textContent = file.name;
  const meta = label.nextElementSibling;
  if (meta) {
    meta.textContent = `${formatBytes(file.size)}${writable ? " · 可写入真实文件" : ""}`;
  }
  label.classList.add("has-file");
}

function isSupportedFile(file) {
  return /\.(docx|xlsx)$/i.test(file.name);
}

function isSupportedSourceFile(file) {
  return /\.(docx|xlsx|pdf)$/i.test(file.name);
}

function renderFileName(input, label) {
  const file = input.files && input.files[0];
  if (input === sourceInput) {
    renderSourceFiles(selectedSourceFiles, label);
    return;
  }
  if (!file) {
    label.textContent = "尚未选择文件";
    const meta = label.nextElementSibling;
    if (meta) meta.textContent = "支持 .docx / .xlsx";
    label.classList.remove("has-file");
    return;
  }
  label.textContent = file.name;
  const meta = label.nextElementSibling;
  if (meta) {
    const writable = input === templateInput && (selectedTemplateHandle || selectedTemplatePath);
    meta.textContent = `${formatBytes(file.size)}${writable ? " · 可写回" : ""}`;
  }
  label.classList.add("has-file");
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function resetResult(text, warn = false) {
  message.textContent = text;
  message.classList.toggle("warn", warn);
  if (warn) {
    updateSteps("idle");
  }
  summary.classList.add("hidden");
  summary.innerHTML = "";
}

async function renderResult(payload) {
  updateSteps("match");
  const warning = payload.warning ? ` ${payload.warning}` : "";
  const sourceFields = Array.isArray(payload.sourceFields) ? payload.sourceFields : [];
  const slots = Array.isArray(payload.slots) ? payload.slots : [];
  const fills = Array.isArray(payload.fills) ? payload.fills : [];

  summary.classList.remove("hidden");
  summary.innerHTML = `
    <div class="metric"><span>已识别</span><strong>${sourceFields.length} 项</strong></div>
    <div class="metric"><span>待填项</span><strong>${slots.length} 项</strong></div>
    <div class="metric"><span>已填入</span><strong>${fills.length} 项</strong></div>
    <div class="safety"><strong>安全写入</strong><span>系统会先生成处理结果，再写回待填写资料原位置。</span></div>
  `;

  updateSteps("write");
  message.textContent = "正在写入待填写文件。";
  await overwriteTemplateFile(payload);

  updateSteps("done");
  completedFilePath = payload.writtenPath || selectedTemplatePath;
  message.textContent = `已填入待填写资料，模式：${modeName(payload.mode)}。${fills.length} 个字段已填充。${warning}`;
  message.classList.toggle("warn", Boolean(payload.warning));
  if (lastRun) {
    lastRun.textContent = `最近运行：${new Date().toLocaleTimeString("zh-CN", { hour12: false })}`;
  }
}

async function renderResultWithoutWrite(payload) {
  updateSteps("match");
  const warning = payload.warning ? ` ${payload.warning}` : "";
  const sourceFields = Array.isArray(payload.sourceFields) ? payload.sourceFields : [];
  const slots = Array.isArray(payload.slots) ? payload.slots : [];
  const fills = Array.isArray(payload.fills) ? payload.fills : [];

  if (payload.sourcePaths) {
    selectedSourcePaths = payload.sourcePaths;
  }
  if (payload.templatePath) {
    selectedTemplatePath = payload.templatePath;
  }
  if (payload.outputPath) {
    completedFilePath = payload.outputPath;
  }

  summary.classList.remove("hidden");
  summary.innerHTML = `
    <div class="metric"><span>已识别</span><strong>${sourceFields.length} 项</strong></div>
    <div class="metric"><span>待填项</span><strong>${slots.length} 项</strong></div>
    <div class="metric"><span>已填入</span><strong>${fills.length} 项</strong></div>
    <div class="safety"><strong>处理完成</strong><span>已生成结果文件，可点击「打开」按钮查看。</span></div>
  `;

  updateSteps("done");
  message.textContent = `智能匹配完成，模式：${modeName(payload.mode)}。${fills.length} 个字段已识别。${warning}`;
  message.classList.toggle("warn", Boolean(payload.warning));
  if (lastRun) {
    lastRun.textContent = `最近运行：${new Date().toLocaleTimeString("zh-CN", { hour12: false })}`;
  }
}

async function parseJsonResponse(response) {
  try {
    return await response.json();
  } catch {
    return { detail: `服务返回异常：HTTP ${response.status}` };
  }
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    throw new Error(payload.detail || "操作失败");
  }
  return payload;
}

async function stageDraggedFiles(files, role) {
  const formData = new FormData();
  formData.append("role", role);
  files.forEach((file) => formData.append("files", file));
  const response = await fetch("/api/stage-files", {
    method: "POST",
    body: formData,
  });
  const payload = await parseJsonResponse(response);
  if (!response.ok) {
    throw new Error(payload.detail || "暂存文件失败");
  }
  return {
    files: Array.isArray(payload.files) ? payload.files : [],
    paths: Array.isArray(payload.paths) ? payload.paths : [],
  };
}

function renderHealth(text) {
  if (!health) return;
  health.innerHTML = `<span class="dot"></span>${escapeHtml(text)}`;
}

function updateFileCardState(input) {
  const card = input.closest(".file-card");
  if (!card) return;
  const hasFiles = input === sourceInput ? selectedSourceFiles.length > 0 : Boolean(selectedTemplateFile || (input.files && input.files[0]));
  card.classList.toggle("has-file", hasFiles);
}

function updateSteps(stage) {
  const order = ["source", "target", "match", "write"];
  const stageMap = {
    idle: -1,
    source: 0,
    target: 1,
    match: 2,
    write: 3,
    done: 4,
  };
  const activeIndex = stageMap[stage] ?? -1;
  document.querySelectorAll("[data-step]").forEach((step) => {
    const index = order.indexOf(step.dataset.step);
    step.classList.toggle("done", activeIndex === 4 || index < activeIndex);
    step.classList.toggle("active", index === activeIndex);
  });
}

async function getDroppedSupportedFiles(event, { source, maxFiles, writable }) {
  const items = [...event.dataTransfer.items];
  const results = [];
  for (const item of items) {
    if (item.kind !== "file") continue;
    let handle = null;
    if (typeof item.getAsFileSystemHandle === "function") {
      try {
        const candidate = await item.getAsFileSystemHandle();
        if (candidate && candidate.kind === "file") {
          handle = candidate;
        }
      } catch {
        handle = null;
      }
    }
    const file = handle ? await handle.getFile() : item.getAsFile();
    const supported = source ? isSupportedSourceFile(file) : isSupportedFile(file);
    if (!file || !supported) continue;
    if (handle && writable) {
      const options = { mode: "readwrite" };
      try {
        if ((await handle.queryPermission(options)) !== "granted") {
          await handle.requestPermission(options);
        }
      } catch {
        // Some browsers allow reading dragged handles but still require picker-based write permission.
      }
    }
    let filePath = "";
    if (file.path) {
      filePath = file.path;
    } else if (file.webkitRelativePath) {
      filePath = file.webkitRelativePath;
    } else if (handle && handle.name) {
      // 尝试从 handle 获取路径信息（某些环境下可用）
      try {
        const fileHandle = handle;
        if (fileHandle.getFile) {
          filePath = "";
        }
      } catch {
        filePath = "";
      }
    }
    results.push({ file, handle, path: filePath });
    if (results.length >= maxFiles) break;
  }
  return results;
}

async function overwriteTemplateFile(payload) {
  if (payload.writtenPath) {
    selectedTemplatePath = payload.writtenPath;
    selectedTemplateFile = {
      name: payload.writtenPath.split(/[\\/]/).pop() || selectedTemplateFile?.name || "待填写资料",
      size: selectedTemplateFile?.size || 0,
    };
    renderChosenFile(selectedTemplateFile, templateFileName, true);
    return;
  }
  throw new Error("服务没有返回已写入文件路径。");
}

function setInputFiles(input, files) {
  const transfer = new DataTransfer();
  for (const file of files) {
    transfer.items.add(file);
  }
  input.files = transfer.files;
}

function fileInfoToPseudoFile(file) {
  return {
    name: file.name,
    size: file.size || 0,
    path: file.path,
  };
}

function isRealFile(file) {
  return file instanceof File;
}

async function openRealFile(path) {
  await postJson("/api/open-file", { path });
}

function base64ToBlob(base64, mimeType) {
  const binary = atob(base64);
  const chunks = [];
  for (let start = 0; start < binary.length; start += 8192) {
    const slice = binary.slice(start, start + 8192);
    const bytes = new Uint8Array(slice.length);
    for (let index = 0; index < slice.length; index += 1) {
      bytes[index] = slice.charCodeAt(index);
    }
    chunks.push(bytes);
  }
  return new Blob(chunks, { type: mimeType });
}

function modeName(mode) {
  const names = {
    ai: "AI 智能匹配",
    heuristic: "规则兜底",
    ai_with_heuristic_fallback: "AI + 规则兜底",
    heuristic_after_ai_error: "规则兜底",
  };
  return names[mode] || mode;
}

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
