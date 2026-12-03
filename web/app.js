"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("analysis-form");
const comment = byId("comment");
const selectModel = byId("model");
const submit = byId("submit");
const appStatus = byId("app-status");
const fileForm = byId("file-form");
const fileInput = byId("file-input");
const fileField = byId("file-field");
const fileModel = byId("file-model");
const fileStatus = byId("file-status");
const fileOutput = byId("file-output");
const filePrev = byId("file-prev");
const fileNext = byId("file-next");
const integer = new Intl.NumberFormat("vi-VN");
const decimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 1 });
const sentiments = [
  { id: "POS", name: "Tích cực" },
  { id: "NEG", name: "Tiêu cực" },
  { id: "NEU", name: "Trung tính" },
];
const samples = [
  "Phim hay thật, đoạn cuối xúc động quá. Diễn xuất đỉnh, xem xong vẫn còn nhớ.",
  "Phim ko hay lắm",
  "Phim có hai phần, p2 chiếu trên Netflix rồi hả m?",
];
const filePageSize = 10;
let state = null;
let activeRequest = null;
let latestNormalized = "";
let fileResult = null;
let filePage = 0;
let fileBusy = false;

function navigate() {
  if (location.hash === "#main") return;
  const fileMode = location.hash === "#phan-tich-tep";
  byId("phan-tich").hidden = fileMode;
  byId("phan-tich-tep").hidden = !fileMode;
  const active = fileMode ? "#phan-tich-tep" : "#phan-tich";
  for (const link of document.querySelectorAll(".analysis-modes a")) {
    if (link.hash === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function scoreRow({ id, name }, value, max, displayed) {
  const row = document.createElement("div");
  row.className = "score";
  row.dataset.tone = id;
  const caption = document.createElement("strong");
  caption.textContent = id;
  const progress = document.createElement("progress");
  progress.max = max;
  progress.value = value;
  progress.setAttribute("aria-label", name + " " + displayed);
  const output = document.createElement("output");
  output.textContent = displayed;
  row.append(caption, progress, output);
  return row;
}

function commentBadge(label, tone) {
  const badge = document.createElement("span");
  badge.className = "tag comment-label";
  badge.textContent = label;
  if (tone) badge.dataset.tone = tone;
  return badge;
}

function fileCommentRow(entry) {
  const row = document.createElement("li");
  row.className = "file-comment";
  const header = document.createElement("div");
  header.className = "file-row-heading";
  const source = document.createElement("span");
  source.className = "file-row-source";
  source.textContent = "Dòng " + integer.format(entry.row) + (entry.id ? " · ID " + entry.id : "");
  header.append(source);
  if (entry.label || entry.error) {
    header.append(commentBadge(entry.label ?? "Bỏ qua", entry.label));
  }
  const versions = document.createElement("dl");
  versions.className = "comment-versions";
  for (const [title, value] of [
    ["Trước chuẩn hóa V2", entry.text ?? "Ô trống"],
    entry.error ? ["Lý do bỏ qua", entry.error] : ["Sau chuẩn hóa V2", entry.normalized],
  ]) {
    const version = document.createElement("div");
    const heading = document.createElement("dt");
    const body = document.createElement("dd");
    heading.textContent = title;
    body.textContent = value;
    version.append(heading, body);
    versions.append(version);
  }
  row.append(header, versions);
  return row;
}

async function fetchJson(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Máy chủ chưa trả kết quả.");
  return data;
}

function renderFilePage() {
  const { comments } = fileResult;
  const start = filePage * filePageSize;
  const end = Math.min(start + filePageSize, comments.length);
  byId("file-range").textContent = integer.format(start + 1) + "–" + integer.format(end)
    + " / " + integer.format(comments.length) + " dòng";
  filePrev.disabled = filePage === 0;
  fileNext.disabled = end === comments.length;
  byId("file-results").replaceChildren(...comments.slice(start, end).map(fileCommentRow));
  fileOutput.hidden = false;
}

async function analyzeFile() {
  const file = fileInput.files[0];
  if (!state || !file || fileBusy) return;
  const format = file.name.split(".").pop().toLowerCase();
  fileOutput.hidden = true;
  fileResult = null;
  fileBusy = true;
  const controls = [fileInput, fileField, byId("file-submit")];
  fileModel.disabled = true;
  for (const control of controls) control.disabled = true;
  const model = fileModel.value;
  const runsOnModal = state?.models.some((item) => item.id === model && item.provider === "modal");
  fileStatus.textContent = runsOnModal ? "Đang chuẩn hóa và gán nhãn theo lô trên Modal…" : "Đang xử lý tệp…";
  try {
    const query = new URLSearchParams({ format, model, field: fileField.value.trim() });
    const result = await fetchJson("/api/analyze/file?" + query, {
      method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file,
    });
    fileResult = { ...result, source_file: file.name };
    filePage = 0;
    const skipped = result.comments.length - result.processed;
    const detail = result.model
      ? sentiments.map(({ id }) => id + " " + integer.format(result.counts[id] ?? 0)).join(" · ")
      : "";
    fileStatus.textContent = [result.sheet && "Sheet " + result.sheet, result.model,
      integer.format(result.processed) + " dòng đã xử lý", detail,
      skipped && integer.format(skipped) + " dòng bỏ qua"].filter(Boolean).join(" · ");
    renderFilePage();
  } catch (error) {
    fileStatus.textContent = error.message || "Không xử lý được tệp.";
  } finally {
    fileBusy = false;
    for (const control of controls) control.disabled = false;
    fileModel.disabled = state.models.length === 0;
  }
}

function setBusy(busy) {
  submit.disabled = busy || state === null;
  form.setAttribute("aria-busy", String(busy));
  submit.textContent = busy ? "Đang phân tích" : selectModel.value ? "Phân tích →" : "Chuẩn hóa →";
}

function showRuntime() {
  const model = state?.models.find((item) => item.id === selectModel.value);
  const message = byId("model-runtime");
  message.hidden = model?.provider !== "modal";
  message.textContent = "Chạy dự đoán trên Modal. Lượt đầu có thể cần chờ máy khởi động.";
}

function invalidate() {
  activeRequest?.abort();
  activeRequest = null;
  setBusy(false);
  byId("char-count").textContent = integer.format(comment.value.length) + " / 2.000 ký tự";
  byId("form-error").hidden = true;
  byId("result-data").hidden = true;
  byId("model-comparison").hidden = true;
  byId("copy").hidden = true;
  byId("copy-status").textContent = "";
  byId("normalized").dataset.empty = "true";
  byId("normalized").textContent = "Kết quả sẽ hiện ở đây.";
}

function showResult(result, baseline) {
  latestNormalized = result.normalized;
  delete byId("normalized").dataset.empty;
  byId("normalized").textContent = latestNormalized;
  byId("copy").hidden = false;
  byId("copy-status").textContent = result.changed ? "Văn bản đã được chuẩn hóa." : "Văn bản giữ nguyên sau chuẩn hóa.";
  if (!result.label) return;

  const predicted = sentiments.find((item) => item.id === result.label);
  byId("result-data").hidden = false;
  const badge = byId("result-tag");
  badge.textContent = result.label;
  badge.dataset.tone = result.label;
  byId("prediction").dataset.label = result.label;
  byId("prediction-name").textContent = predicted.name;
  byId("prediction-model").textContent = result.provider === "modal" ? result.model + " · Modal" : result.model;
  const probability = result.score_kind !== "margin";
  byId("score-kind").textContent = {probability: "Xác suất NB", softmax: "Điểm softmax", margin: "Điểm quyết định SVM"}[result.score_kind];
  byId("score-note").textContent = {
    probability: "Xác suất do mô hình Naive Bayes ước lượng.",
    softmax: "Điểm softmax theo ba lớp, chưa hiệu chỉnh xác suất.",
    margin: "Thanh dài hơn tương ứng với điểm SVM cao hơn. Dấu và giá trị gốc nằm bên phải.",
  }[result.score_kind];
  const radius = Math.max(0.01, ...Object.values(result.scores).map(Math.abs));
  byId("scores").replaceChildren(...sentiments.map((sentiment) => {
    const value = result.scores[sentiment.id];
    return scoreRow(sentiment, probability ? value : value + radius,
      probability ? 1 : 2 * radius, probability ? percent.format(value) : decimal.format(value));
  }));
  if (baseline?.label) {
    const label = sentiments.find((sentiment) => sentiment.id === baseline.label);
    byId("baseline-result").textContent = label.name + " · " + label.id;
    byId("model-comparison").dataset.tone = label.id;
    byId("model-comparison").hidden = false;
  }
}

function requestAnalysis(text, model, signal) {
  return fetchJson("/api/analyze", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, model }), signal,
  });
}

async function analyze() {
  if (!state || !comment.value.trim()) return;
  invalidate();
  const controller = new AbortController();
  activeRequest = controller;
  setBusy(true);
  try {
    const model = state.models.find((item) => item.id === selectModel.value);
    const result = requestAnalysis(comment.value, model?.id || null, controller.signal);
    const baseline = model?.provider === "modal"
      ? requestAnalysis(comment.value, "tfidf_word_svm", controller.signal).catch(() => null)
      : null;
    const [payload, reference] = await Promise.all([result, baseline]);
    if (activeRequest === controller) showResult(payload, reference);
  } catch (error) {
    if (activeRequest !== controller) return;
    const message = byId("form-error");
    message.textContent = error.message || "Không phân tích được bình luận.";
    message.hidden = false;
  } finally {
    if (activeRequest === controller) {
      activeRequest = null;
      setBusy(false);
    }
  }
}

async function initialize() {
  try {
    state = await fetchJson("/api/status");
    const groups = new Map();
    for (const model of state.models) {
      if (!groups.has(model.provider)) {
        const group = document.createElement("optgroup");
        group.label = model.provider === "modal" ? "BERT trên Modal" : "Baseline trên máy";
        groups.set(model.provider, group);
      }
      groups.get(model.provider).append(new Option(model.name, model.id));
    }
    for (const select of [selectModel, fileModel]) {
      select.append(...Array.from(groups.values(), (group) => group.cloneNode(true)));
      select.disabled = !state.models.length;
    }
    if (state.models.length) {
      appStatus.textContent = integer.format(state.models.length) + " mô hình sẵn sàng";
    } else {
      appStatus.textContent = "Chuẩn hóa sẵn sàng";
      const notice = byId("model-notice");
      notice.textContent = state.message || "Cần snapshot train V2 để bật dự đoán cảm xúc.";
      notice.hidden = false;
    }
    byId("file-submit").disabled = false;
    setBusy(false);
  } catch {
    appStatus.dataset.error = "";
    appStatus.textContent = "Mất kết nối máy chủ";
  }
}

fileForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void analyzeFile();
});
fileInput.addEventListener("change", () => {
  fileOutput.hidden = true;
  fileStatus.textContent = "";
  fileResult = null;
});
filePrev.addEventListener("click", () => {
  filePage -= 1;
  renderFilePage();
});
fileNext.addEventListener("click", () => {
  filePage += 1;
  renderFilePage();
});
byId("file-download").addEventListener("click", () => {
  const data = new Blob([JSON.stringify(fileResult, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(data);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileResult.source_file.replace(/\.[^.]+$/, "") + "-ket-qua.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  void analyze();
});
comment.addEventListener("input", invalidate);
selectModel.addEventListener("change", () => {
  invalidate();
  showRuntime();
});
for (const button of document.querySelectorAll("[data-sample]")) {
  button.addEventListener("click", () => {
    comment.value = samples[Number(button.dataset.sample)];
    if (state) void analyze();
    else invalidate();
  });
}
byId("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(latestNormalized);
    byId("copy-status").textContent = "Đã sao chép.";
  } catch {
    byId("copy-status").textContent = "Hãy bôi đen và sao chép văn bản.";
  }
});
window.addEventListener("hashchange", navigate);
navigate();
invalidate();
void initialize();
