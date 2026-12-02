import {createRegionEditor} from "./document-regions.js";
import {portraitBlurAdvice} from "./portrait-hint.js";
import {checkResponse, unpack} from "./studio-api.js";

const byId = (id) => document.getElementById(id);
const controls = Object.fromEntries([
  "image-title", "dimensions", "provenance", "viewer", "stage", "frame", "result", "left", "baseline",
  "divider", "split", "tags", "left-label", "right-label", "reference-btn", "zoom", "download", "drop", "file",
  "creativity-settings", "creativity", "creativity-value", "engine", "engine-note", "run", "status", "baseline-score-label", "bicubic-score", "imagesr-score", "method-score-label", "score-note",
  "portrait-options", "portrait-advice", "portrait-switch", "use-sample", "connection", "connection-label",
  "online-engine", "evidence", "evidence-title", "scores", "sample-credit", "present", "present-label", "sweep",
  "samples-title", "sample-topic", "sample-browser", "sample-preview", "sample-image", "sample-name",
  "sample-slider", "sample-position", "sample-prev", "sample-next",
].map((id) => [id, byId(id)]));
const radios = [...document.querySelectorAll('[name="scale"]')];
const views = [...document.querySelectorAll("[data-view]")];
const score = (value) => Number.isFinite(value) ? `${value.toFixed(2)} dB` : "—";
const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });
const sizes = (size) => size.map((side) => number.format(side)).join(" × ");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

let item;
let activeSample;
let sampleEntries = [];
let visibleSamples = [];
let sampleIndex = 0;
let view = "compare";
let zoom = 1;
let busy = false;
let sweepFrame = null;
let fullscreenChanging = false;
let uploadScale = 2;
let localAvailable = false;
let swinirAvailable = false;
let restoreAvailable = false;
let limits = {};
let temporaryURLs = [];
const limit = 10 * 1024 * 1024;
const allowed = new Set(["image/png", "image/jpeg", "image/webp"]);
let sampleFolder = new URLSearchParams(location.search).get("bo") === "quay" ? "samples/video" : "samples";
const asset = (key, kind) => `${sampleFolder}/${key}-${kind}.png`;
const fixedScale = (method) => ["swinir", "paper", "portrait", "restore"].includes(method);
const portraitEngine = () => item?.portraitEngine ?? "swinir";
const selectedEngine = () => controls.engine.value === "portrait" ? portraitEngine() : controls.engine.value;
const paper = createRegionEditor(() => {
  view = "input";
  resetZoom();
  showStatus();
  renderView();
}, () => { void detectPaperRegions(true); });

function showStatus(message = "", isError = false) {
  controls.status.hidden = !message;
  controls.status.textContent = message;
  controls.status.classList.toggle("error", isError);
}

function applySplit() {
  controls.frame.style.setProperty("--split", controls.split.value + "%");
}

function stopSweep() {
  if (sweepFrame !== null) cancelAnimationFrame(sweepFrame);
  sweepFrame = null;
  controls.sweep.setAttribute("aria-pressed", "false");
  controls.sweep.textContent = "Quét";
}

function sweepComparison({loop = false} = {}) {
  if (sweepFrame !== null) {
    stopSweep();
    return;
  }
  if (!item?.result || view !== "compare" || reduceMotion.matches) return;
  controls.sweep.setAttribute("aria-pressed", "true");
  controls.sweep.textContent = "Dừng";
  const started = performance.now();
  const initial = Number(controls.split.value);
  const lead = 650;
  const travel = 2300;

  function animate(now) {
    const elapsed = now - started;
    let from = 12;
    let to = 88;
    let phase = (elapsed - lead) / travel;
    if (elapsed < lead) {
      from = initial;
      to = 12;
      phase = Math.max(0, elapsed / lead);
    } else if (loop) {
      phase %= 2;
    } else if (phase >= 1) {
      from = 88;
      to = 50;
      phase = Math.min(1, (elapsed - lead - travel) / lead);
    }
    const smooth = (1 - Math.cos(Math.PI * phase)) / 2;
    controls.split.value = Math.round(from + (to - from) * smooth);
    applySplit();
    if (!loop && elapsed >= 2 * lead + travel) stopSweep();
    else sweepFrame = requestAnimationFrame(animate);
  }

  sweepFrame = requestAnimationFrame(animate);
}

function setPresentation(enabled) {
  if (enabled && !item) return;
  document.body.classList.toggle("presentation", enabled);
  controls.present.setAttribute("aria-pressed", String(enabled));
  controls["present-label"].textContent = enabled ? "Thoát trình chiếu" : "Trình chiếu";
  if (enabled) window.scrollTo(0, 0);
  else stopSweep();
}

async function toggleFullscreen() {
  if (fullscreenChanging) return;
  const viewer = controls.viewer;
  const entering = viewer.classList.toggle("fullscreen-view");
  if (!entering && document.fullscreenElement !== viewer) return;
  if (entering && !document.fullscreenEnabled) return;

  fullscreenChanging = true;
  try {
    if (entering) await viewer.requestFullscreen();
    else await document.exitFullscreen();
  } catch {
    // The recording view can still fill the tab if native fullscreen is unavailable.
  } finally {
    fullscreenChanging = false;
  }
}

function resetZoom() {
  zoom = 1;
  controls.zoom.textContent = "1×";
  controls.frame.style.setProperty("--zoom", 1);
  controls.frame.style.setProperty("--pan-x", "50%");
  controls.frame.style.setProperty("--pan-y", "50%");
}

function updatePortraitOptions() {
  const show = controls.engine.value === "portrait" && !!item?.file;
  const usingBicubic = portraitEngine() === "bicubic";
  controls["portrait-options"].hidden = !show || !(item.portraitBlur || usingBicubic || !swinirAvailable);
  controls["portrait-advice"].textContent = usingBicubic
    ? "Đã chọn Bicubic cho lượt phóng tiếp theo."
    : item?.portraitBlur
      ? "Ảnh có dấu hiệu nhòe nặng. Bicubic dùng để xem lớn với độ mờ hiện có."
      : "Bạn có thể tiếp tục bằng Bicubic ×4.";
  controls["portrait-switch"].textContent = usingBicubic ? "Dùng SwinIR ×4" : "Dùng Bicubic ×4";
  controls["portrait-switch"].hidden = usingBicubic && !swinirAvailable;
  controls["portrait-switch"].disabled = busy;
}

async function assessPortrait(preview) {
  const current = item;
  if (controls.engine.value !== "portrait" || !current?.file || current.portraitBlur !== undefined) return;
  current.portraitBlur = false;
  try {
    if (!preview) {
      preview = new Image();
      preview.src = current.input;
      await preview.decode();
    }
    current.portraitBlur = portraitBlurAdvice(preview);
  } catch {
    // An unavailable preview leaves the user's engine selection intact.
  }
  if (item === current) updatePortraitOptions();
}

function updateEngine() {
  const method = controls.engine.value;
  const engine = selectedEngine();
  const needsModel = (engine === "local" && !localAvailable) || (engine === "swinir" && !swinirAvailable)
    || (engine === "restore" && !restoreAvailable);
  const fixed = fixedScale(method);
  const scale = fixed ? 4 : uploadScale;
  radios.find((radio) => Number(radio.value) === scale).checked = true;
  radios.forEach((radio) => { radio.disabled = busy || (fixed && radio.value === "2"); });
  paper.setMode(method === "paper", busy);
  controls.zoom.disabled = !item || paper.view(view === "input" && zoom === 1);
  controls.run.disabled = busy || !item?.file || needsModel;
  controls["creativity-settings"].hidden = method !== "local" && method !== "space";
  const limit = limits[engine];
  const cap = limit ? ` Đầu ra tối đa ${number.format(limit.side)} px mỗi cạnh và ${number.format(limit.pixels / 1_000_000)} MP.` : "";
  const notes = {
    bicubic: "Nội suy mượt từ ảnh đầu vào.",
    fidelity: "Nội suy và làm nét có giới hạn trên máy. Phù hợp với chữ, đường kẻ và hoa văn.",
    local: needsModel ? "Cần chạy setup-offline.command để cài trọng số." : "Kandinsky chạy trên GPU Apple.",
    paper: "Giữ Bicubic trong vùng khoanh và làm nét nhẹ phần còn lại trên máy.",
    restore: needsModel ? "Chạy setup-portrait-restore.command để cài mô hình."
      : "Dùng khi ảnh bị rung. Soi mắt và tóc ở bản đối chiếu trước khi tải.",
    portrait: portraitEngine() === "bicubic" ? "Bicubic ×4 phóng ảnh ngay trên máy."
      : needsModel ? "Cần chạy setup-swinir-edges.command để dùng SwinIR."
        : "SwinIR Chi tiết biên ×4 làm rõ nhẹ mắt và tóc trên máy.",
    swinir: needsModel ? "Cần chạy setup-swinir-edges.command để cài trọng số."
      : "Phóng ảnh chụp ×4 và bổ sung chi tiết quanh biên đã có. Hai mô hình chạy trên CPU của máy.",
    space: "Khi bấm Phóng ảnh, Studio gửi ảnh đến Space của Kandinsky Lab.",
  };
  controls["engine-note"].textContent = notes[method] + cap;
  updatePortraitOptions();
}

function setBusy(next, caption = "Đang phóng ảnh…") {
  busy = next;
  controls.file.disabled = next;
  controls.creativity.disabled = next;
  controls.engine.disabled = next;
  updateSampleControls();
  updateEngine();
  controls.run.textContent = next ? caption : "Phóng ảnh";
  controls.run.classList.toggle("loading", next);
}

function renderView() {
  if (!item) return;
  const compare = view === "compare" && item.result;
  const showingResult = (compare || view === "result") && item.result;
  const image = view === "reference" ? item.reference : (showingResult ? item.result : item.input);
  const dimensions = view === "input" || !item.result ? item.inputSize : item.outputSize;
  controls.result.src = image;
  controls.result.alt = view === "reference" ? "Ảnh gốc độ phân giải cao" : (showingResult ? "Ảnh đã phóng" : "Ảnh đầu vào");
  controls.frame.style.setProperty("--ratio", dimensions[0] / dimensions[1]);
  controls.left.hidden = controls.divider.hidden = controls.split.hidden = controls.tags.hidden = !compare;
  controls.sweep.hidden = !compare || reduceMotion.matches;
  if (compare) {
    controls.baseline.src = item.engine === "bicubic" ? item.input : item.baseline;
    controls.baseline.alt = item.engine === "bicubic" ? "Ảnh đầu vào" : "Ảnh đối chiếu bicubic";
  }
  controls.zoom.disabled = paper.view(view === "input" && zoom === 1);
  views.forEach((button) => {
    button.setAttribute("aria-pressed", button.dataset.view === view ? "true" : "false");
  });
}

function render() {
  controls["image-title"].textContent = item.name;
  controls["image-title"].title = item.name;
  controls.present.disabled = false;
  const bicubic = item.engine === "bicubic";
  const baselineLabel = bicubic ? "Ảnh đầu vào" : "Bicubic";
  controls["left-label"].textContent = baselineLabel;
  controls["baseline-score-label"].textContent = baselineLabel;
  const creativity = item.creativity == null ? "" : ` · Sáng tạo ${item.creativity}`;
  const resultLabel = {
    fidelity: "Giữ cấu trúc", bicubic: "Bicubic", paper: "Giấy tờ",
    swinir: "SwinIR · Chi tiết biên", restore: "Khử rung và tăng nét",
  }[item.engine] ?? "ImageSR 2.0";
  controls["right-label"].textContent = resultLabel;
  controls["method-score-label"].textContent = resultLabel;
  controls.dimensions.textContent = item.result
    ? `${sizes(item.inputSize)} → ${sizes(item.outputSize)} px · ×${item.scale}` + creativity
    : `${sizes(item.inputSize)} px`;
  controls.provenance.hidden = Boolean(item.file);
  controls.provenance.textContent = item.provenance ?? "Ảnh mẫu";
  controls["reference-btn"].hidden = !item.reference;
  controls["reference-btn"].disabled = !item.reference;
  views.filter((button) => ["compare", "result"].includes(button.dataset.view))
    .forEach((button) => { button.disabled = !item.result; });
  controls.download.hidden = !item.result;
  if (item.result) {
    controls.download.href = item.result;
    const fileMethod = {
      fidelity: "giu-cau-truc", bicubic: "bicubic", paper: "giay-to",
      swinir: "swinir-chi-tiet-bien", restore: "khu-rung-tang-net",
    }[item.engine] ?? "imagesr";
    controls.download.download = `${item.name.replace(/\.[^.]+$/, "")}-${fileMethod}-${item.scale}x.png`;
  }
  controls["bicubic-score"].textContent = score(item.psnr?.bicubic);
  controls["imagesr-score"].textContent = score(item.psnr?.imagesr);
  const hasCredit = Boolean(item.note);
  controls.evidence.hidden = !(item.reference || item.seconds != null || hasCredit);
  controls["evidence-title"].textContent = item.reference ? "Độ sát ảnh gốc" : "Thông tin xử lý";
  controls.scores.hidden = !item.reference;
  controls["sample-credit"].hidden = !hasCredit;
  controls["sample-credit"].textContent = item.note ?? "";
  const elapsed = item.seconds == null ? "" : `Thời gian xử lý ${number.format(item.seconds)} giây.`;
  controls["score-note"].hidden = !item.reference && !elapsed;
  controls["score-note"].textContent = item.reference
    ? `PSNR đo độ khớp điểm ảnh với ảnh gốc HD. ${elapsed}`
    : elapsed;
  updateEngine();
  renderView();
}

function releaseURLs() {
  temporaryURLs.forEach((url) => URL.revokeObjectURL(url));
  temporaryURLs = [];
}

function selectSample(key, sample, {keepFraming = false} = {}) {
  if (busy) return;
  if (!keepFraming) stopSweep();
  releaseURLs();
  activeSample = key;
  paper.setImage();
  item = {
    ...sample,
    inputSize: sample.input, outputSize: sample.output,
    input: asset(key, "input"), reference: sample.hasReference === false ? null : asset(key, "reference"),
    baseline: asset(key, "bicubic"), result: asset(key, "imagesr"),
  };
  view = "compare";
  if (!keepFraming) {
    controls.split.value = 50;
    applySplit();
    resetZoom();
  }
  updateSampleControls();
  showStatus();
  render();
}

async function useSample() {
  const [key, sample] = visibleSamples[sampleIndex] ?? [];
  if (!sample || busy) return;
  let selected;
  setBusy(true, "Đang mở ảnh…");
  try {
    const response = await fetch(asset(key, "input"));
    if (!response.ok) throw new Error("Chưa mở được ảnh mẫu.");
    selected = new File([await response.blob()], `${sample.name}.png`, {type: "image/png"});
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    setBusy(false);
  }
  if (!selected) return;
  const method = sample.engine === "restore"
    ? (restoreAvailable ? "restore" : "bicubic")
    : sample.engine === "swinir" ? (swinirAvailable ? "swinir" : "fidelity")
      : sample.engine === "fidelity" ? "fidelity" : undefined;
  await selectFile(selected, method, method ? sample.scale : undefined);
}

async function selectFile(file, method, scale) {
  if (!file || busy) return;
  if (!allowed.has(file.type) || file.size > limit) {
    showStatus("Hãy chọn ảnh PNG, JPG hoặc WebP tối đa 10 MiB.", true);
    return;
  }
  const url = URL.createObjectURL(file);
  setBusy(true, "Đang mở ảnh…");
  const preview = new Image();
  preview.src = url;
  const decoded = await preview.decode().then(() => true, () => false);
  setBusy(false);
  if (!decoded) {
    URL.revokeObjectURL(url);
    showStatus("Trình duyệt không đọc được ảnh đã chọn.", true);
    return;
  }

  stopSweep();
  releaseURLs();
  temporaryURLs.push(url);
  item = { name: file.name, file, input: url, inputSize: [preview.naturalWidth, preview.naturalHeight] };
  activeSample = null;
  if (method) controls.engine.value = method;
  if (scale && !fixedScale(controls.engine.value)) uploadScale = scale;
  paper.setImage(item.inputSize);
  view = "input";
  resetZoom();
  updateSampleControls();
  showStatus();
  render();
  void assessPortrait(preview);
  void detectPaperRegions();
}

async function detectPaperRegions(retry = false) {
  if (busy || controls.engine.value !== "paper" || !item?.file || paper.hasRegions()) return;
  if (!retry && item.paperScanAttempted) return;
  item.paperScanAttempted = true;
  setBusy(true, "Đang dò vùng…");
  showStatus("Đang dò chữ và mã vạch trên máy…");
  try {
    const response = await fetch("/api/paper-regions", {
      method: "POST",
      headers: {"Content-Type": "application/octet-stream"},
      body: item.file,
      signal: AbortSignal.timeout(18000),
    });
    await checkResponse(response, "Chưa dò được vùng. Bạn có thể tự khoanh vùng.");
    const suggestion = await response.json();
    if (suggestion.size?.join(",") !== item.inputSize.join(",")) {
      throw new Error("Kích thước dò vùng không khớp ảnh.");
    }
    if (!suggestion.boxes.length) {
      const messages = {
        unavailable: "Chưa dò được bố cục bằng Tesseract. Bạn có thể tự khoanh vùng.",
        uncertain: "Chưa xác định rõ vùng mã vạch. Studio sẽ dùng Bicubic toàn ảnh nếu bạn để trống vùng bảo vệ.",
        empty: "Chưa tìm thấy vùng. Hãy kiểm ảnh và khoanh vùng cần giữ.",
      };
      showStatus(messages[suggestion.status] ?? messages.empty);
      return;
    }
    paper.setSuggestions(suggestion.boxes);
    showStatus(`Đề xuất ${suggestion.boxes.length} vùng. Kiểm lại và chỉnh nếu cần, rồi bấm Phóng ảnh.`);
  } catch (error) {
    showStatus(error.message || "Chưa dò được vùng. Bạn có thể tự khoanh vùng.", true);
  } finally {
    setBusy(false);
  }
}

function trackProgress(id, model) {
  const controller = new AbortController();
  let previous = "";
  const timer = setInterval(async () => {
    try {
      const response = await fetch(`/api/progress?id=${id}`, {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(2500)]),
      });
      if (!response.ok) return;
      const state = await response.json();
      if (controller.signal.aborted) return;
      const messages = {
        loading: `Đang nạp ${model}…`,
        deblur: "Đang khử rung…",
        details: "Đang tăng chi tiết…",
        encoding: "Đang xuất PNG…",
        tiles: `Đã xử lý ${state.complete}/${state.total} ô…`,
      };
      const message = messages[state.stage];
      if (message && message !== previous) showStatus(message);
      previous = message;
    } catch {
      // The next request can recover progress while the inference keeps running.
    }
  }, 3000);
  return () => {
    clearInterval(timer);
    controller.abort();
  };
}

async function run() {
  if (busy || !item?.file) return;
  const scale = Number(radios.find((radio) => radio.checked).value);
  const creativity = Number(controls.creativity.value);
  const [width, height] = item.inputSize.map((side) => side * scale);
  const engine = selectedEngine();
  const cap = limits[engine];
  if (cap && (Math.max(width, height) > cap.side || width * height > cap.pixels)) {
    showStatus(`Kết quả vượt ${number.format(cap.side)} px mỗi cạnh hoặc ${number.format(cap.pixels / 1_000_000)} MP. Hãy ${fixedScale(controls.engine.value) ? "chọn ảnh nhỏ hơn" : "chọn ×2 hoặc ảnh nhỏ hơn"}.`, true);
    return;
  }
  const model = {local: "Kandinsky", swinir: "SwinIR", restore: "mô hình khử rung"}[engine];
  const job = crypto.randomUUID();
  let stopProgress;
  setBusy(true);
  stopSweep();
  showStatus(engine === "space" ? `Đang chờ Space xử lý ×${scale}…` : `Đang xử lý ×${scale} trên máy…`);
  try {
    if (model) stopProgress = trackProgress(job, model);
    const response = await fetch("/api/enhance", {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream", "X-Scale": scale, "X-Creativity": creativity,
        "X-Engine": engine, "X-Job-Id": job,
        ...(engine === "paper" ? {"X-Protected-Regions": paper.payload()} : {}),
      },
      body: item.file,
      signal: AbortSignal.timeout(model ? 3600000 : 190000),
    });
    await checkResponse(response, "Studio chưa trả được ảnh.");
    const { info, baseline, result } = await unpack(response);
    stopProgress?.();
    temporaryURLs.splice(1).forEach((url) => URL.revokeObjectURL(url));
    const baselineURL = URL.createObjectURL(baseline);
    const resultURL = URL.createObjectURL(result);
    temporaryURLs.push(baselineURL, resultURL);
    Object.assign(item, {
      inputSize: info.input, outputSize: info.output, scale: info.scale, creativity: info.creativity,
      seconds: info.seconds, engine: info.engine, baseline: baselineURL, result: resultURL,
    });
    controls.split.value = 50;
    applySplit();
    resetZoom();
    view = "compare";
    const timing = info.tileGrid ? ` Đã xử lý ${info.tileGrid[0] * info.tileGrid[1]} ô.` : "";
    const load = info.loadSeconds ? ` Nạp mô hình ${info.loadSeconds.toFixed(2)} giây.` : "";
    const protectedNote = info.protectedRegions == null ? "" : (info.protectedRegions
      ? ` Giữ Bicubic ở ${info.protectedRegions} vùng.` : " Bicubic toàn ảnh.");
    showStatus(`Đã phóng ảnh ×${scale} trong ${number.format(info.seconds)} giây.` + timing + load + protectedNote);
    render();
  } catch (error) {
    showStatus(error.name === "TimeoutError" ? "Xử lý quá lâu. Hãy thử một ảnh nhỏ hơn." : error.message, true);
  } finally {
    stopProgress?.();
    setBusy(false);
  }
}

controls.engine.addEventListener("change", () => {
  updateEngine();
  showStatus();
  void assessPortrait();
  void detectPaperRegions();
});
controls["portrait-switch"].addEventListener("click", () => {
  if (busy || !item?.file || controls.engine.value !== "portrait") return;
  item.portraitEngine = portraitEngine() === "bicubic" ? "swinir" : "bicubic";
  updateEngine();
  showStatus();
});
controls.file.addEventListener("change", () => {
  const [file] = controls.file.files;
  controls.file.value = "";
  void selectFile(file);
});
controls.drop.addEventListener("dragover", (event) => {
  event.preventDefault();
  if (!busy) controls.drop.classList.add("dragging");
});
controls.drop.addEventListener("dragleave", () => controls.drop.classList.remove("dragging"));
controls.drop.addEventListener("drop", (event) => {
  event.preventDefault();
  controls.drop.classList.remove("dragging");
  selectFile(event.dataTransfer.files[0]);
});
controls.creativity.addEventListener("input", () => {
  controls["creativity-value"].value = controls.creativity.value;
});
radios.forEach((radio) => radio.addEventListener("change", () => { uploadScale = Number(radio.value); }));
controls.run.addEventListener("click", run);
controls["use-sample"].addEventListener("click", useSample);
controls.present.addEventListener("click", () => setPresentation(!document.body.classList.contains("presentation")));
controls.present.disabled = true;
controls.sweep.addEventListener("click", () => sweepComparison());
controls.split.addEventListener("input", () => {
  stopSweep();
  applySplit();
});
controls.split.addEventListener("pointerdown", stopSweep);
document.addEventListener("keydown", (event) => {
  if (!document.body.classList.contains("presentation")) return;
  if (event.key === "Escape") {
    if (controls.viewer.classList.contains("fullscreen-view")) {
      event.preventDefault();
      void toggleFullscreen();
      return;
    }
    setPresentation(false);
    controls.present.focus();
    return;
  }

  if (event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key.toLowerCase() === "f") {
    event.preventDefault();
    if (!event.repeat) void toggleFullscreen();
    return;
  }

  if (event.shiftKey) return;
  if (event.key === " " && !busy && item?.result && !reduceMotion.matches) {
    event.preventDefault();
    if (event.repeat) return;
    if (view !== "compare") {
      view = "compare";
      renderView();
    }
    sweepComparison({loop: true});
    return;
  }

  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  const count = visibleSamples.length;
  if (busy || !activeSample || count < 2) return;

  event.preventDefault();
  if (event.repeat) return;
  const step = event.key === "ArrowRight" ? 1 : -1;
  const next = (sampleIndex + step + count) % count;
  previewSample(next);
  selectSample(...visibleSamples[next], {keepFraming: true});
});
reduceMotion.addEventListener("change", () => {
  stopSweep();
  renderView();
});
controls.zoom.addEventListener("click", () => {
  zoom = zoom === 4 ? 1 : zoom * 2;
  controls.zoom.textContent = zoom + "×";
  controls.frame.style.setProperty("--zoom", zoom);
  paper.view(view === "input" && zoom === 1);
});
controls.frame.addEventListener("pointermove", (event) => {
  if (zoom === 1 || event.buttons || event.pointerType === "touch") return;
  const rect = controls.frame.getBoundingClientRect();
  controls.frame.style.setProperty("--pan-x", 100 * (event.clientX - rect.left) / rect.width + "%");
  controls.frame.style.setProperty("--pan-y", 100 * (event.clientY - rect.top) / rect.height + "%");
});
new ResizeObserver(([entry]) => {
  controls.stage.style.setProperty("--stage-height", entry.contentRect.height + "px");
}).observe(controls.stage);
views.forEach((button) => button.addEventListener("click", () => {
  stopSweep();
  if (button.dataset.view !== "input") paper.stopDrawing();
  view = button.dataset.view;
  renderView();
}));
controls.zoom.disabled = true;
controls.split.hidden = controls.divider.hidden = controls.tags.hidden = true;

try {
  const response = await fetch("/api/config", {signal: AbortSignal.timeout(5000)});
  if (response.ok) {
    const config = await response.json();
    localAvailable = config.localAvailable;
    swinirAvailable = config.swinirAvailable;
    restoreAvailable = config.restoreAvailable;
    limits = config.limits ?? {};
    controls.connection.hidden = false;
    controls.connection.classList.toggle("online", !config.offline);
    controls["connection-label"].textContent = config.offline ? "Ngoại tuyến" : "Cho phép trực tuyến";
    if (config.offline === false) {
      controls["online-engine"].hidden = false;
      controls["online-engine"].disabled = false;
    }
  }
} catch {
  // Saved comparisons still work independently of the engine configuration.
}
updateEngine();

function updateSampleControls() {
  const count = visibleSamples.length;
  controls["sample-topic"].disabled = busy || sampleEntries.length === 0;
  controls["sample-preview"].disabled = controls["use-sample"].disabled = busy || count === 0;
  controls["sample-slider"].disabled = busy || count < 2;
  controls["sample-prev"].disabled = busy || sampleIndex === 0;
  controls["sample-next"].disabled = busy || sampleIndex >= count - 1;
  controls["sample-preview"].setAttribute(
    "aria-pressed", String(Boolean(activeSample && visibleSamples[sampleIndex]?.[0] === activeSample)),
  );
}

function previewSample(index) {
  sampleIndex = Math.max(0, Math.min(index, visibleSamples.length - 1));
  const [key, sample] = visibleSamples[sampleIndex] ?? [];
  controls["sample-browser"].hidden = !sample;
  if (sample) {
    const preview = sample.hasReference === false ? "imagesr" : "reference";
    controls["sample-image"].src = asset(key, sample.thumbnail ? "thumb" : preview);
    controls["sample-name"].textContent = sample.name;
    controls["sample-name"].title = sample.name;
    controls["sample-preview"].setAttribute("aria-label", `So sánh ${sample.name}`);
    controls["sample-slider"].max = visibleSamples.length;
    controls["sample-slider"].value = sampleIndex + 1;
    controls["sample-slider"].setAttribute("aria-valuetext", `${sampleIndex + 1} / ${visibleSamples.length}, ${sample.name}`);
    controls["sample-position"].textContent = `${sampleIndex + 1} / ${visibleSamples.length}`;
  }
  updateSampleControls();
}

function choosePreview() {
  const entry = visibleSamples[sampleIndex];
  if (entry) selectSample(...entry);
}

function filterSamples() {
  const topic = controls["sample-topic"].value;
  visibleSamples = sampleEntries.filter(([, sample]) => !topic || sample.topic === topic);
  const index = visibleSamples.findIndex(([key]) => key === activeSample);
  previewSample(index);
  if (activeSample && index === -1) choosePreview();
}

controls["sample-topic"].addEventListener("change", filterSamples);
controls["sample-preview"].addEventListener("click", choosePreview);
controls["sample-slider"].addEventListener("input", (event) => previewSample(Number(event.currentTarget.value) - 1));
controls["sample-slider"].addEventListener("change", choosePreview);
for (const [id, direction] of [["sample-prev", -1], ["sample-next", 1]]) {
  controls[id].addEventListener("click", () => {
    previewSample(sampleIndex + direction);
    choosePreview();
  });
}

try {
  let response = await fetch(`${sampleFolder}/results.json`);
  if (sampleFolder !== "samples" && response.status === 404) {
    sampleFolder = "samples";
    response = await fetch(`${sampleFolder}/results.json`);
  }
  if (!response.ok) throw new Error("Không đọc được kết quả ảnh mẫu.");
  const samples = await response.json();
  sampleEntries = Object.entries(samples);
  const topics = [...new Set(Object.values(samples).map((sample) => sample.topic).filter(Boolean))];
  topics.sort((a, b) => a.localeCompare(b, "vi"));
  for (const topic of topics) controls["sample-topic"].add(new Option(topic, topic));
  if (sampleFolder === "samples/video") controls["samples-title"].textContent = "Mẫu quay";
  filterSamples();
  if (!item && !busy) choosePreview();
} catch {
  if (!item) controls.dimensions.textContent = "Không đọc được ảnh mẫu. Hãy chọn một ảnh trên máy.";
}
