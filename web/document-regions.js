const MAX_REGIONS = 12;

export function createRegionEditor(showSource, requestScan) {
  const panel = document.getElementById("paper-settings");
  const overlay = document.getElementById("paper-overlay");
  const draw = document.getElementById("paper-draw");
  const add = document.getElementById("paper-add");
  const scan = document.getElementById("paper-scan");
  const cancel = document.getElementById("paper-cancel");
  const coordinatePanel = document.getElementById("paper-coordinate-panel");
  const coordinates = document.getElementById("paper-coordinates");
  const summary = document.getElementById("paper-summary");
  const list = document.getElementById("paper-regions");
  let size;
  let boxes = [];
  let drawing = false;
  let draft;
  let enabled = false;
  let editing = null;

  function stopDrawing() {
    drawing = false;
    draft = undefined;
  }

  function resetEdit() {
    editing = null;
    coordinates.value = "";
    stopDrawing();
  }

  function position(event) {
    const area = overlay.getBoundingClientRect();
    const clamp = (n) => Math.max(0, Math.min(1, n));
    return [size[0] * clamp((event.clientX - area.left) / area.width),
            size[1] * clamp((event.clientY - area.top) / area.height)];
  }

  function rectangle(a, b) {
    return [Math.floor(Math.min(a[0], b[0])), Math.floor(Math.min(a[1], b[1])),
            Math.ceil(Math.max(a[0], b[0])), Math.ceil(Math.max(a[1], b[1]))];
  }

  function outline(box, label) {
    const [x, y, right, bottom] = box;
    const marker = document.createElement("span");
    marker.className = "paper-box";
    Object.assign(marker.style, {
      left: x * 100 / size[0] + "%", top: y * 100 / size[1] + "%",
      width: (right - x) * 100 / size[0] + "%", height: (bottom - y) * 100 / size[1] + "%",
    });
    marker.textContent = label;
    return marker;
  }

  function renderOverlay() {
    overlay.replaceChildren(...boxes.map((box, i) => outline(box, i + 1)));
    if (draft) overlay.append(outline(rectangle(draft.start, draft.end), ""));
  }

  function renderPanel() {
    draw.textContent = drawing ? "Xong đánh dấu" : editing === null ? "Vẽ vùng trên ảnh" : "Vẽ lại vùng";
    const canAdd = editing !== null || boxes.length < MAX_REGIONS;
    scan.hidden = !enabled || boxes.length > 0;
    cancel.hidden = editing === null;
    cancel.disabled = !enabled;
    add.textContent = editing === null ? "Thêm vùng" : "Lưu vùng";
    draw.setAttribute("aria-pressed", String(drawing));
    draw.disabled = !enabled || (!drawing && !canAdd);
    add.disabled = !enabled || !canAdd;
    coordinates.disabled = !enabled;
    if (!size) summary.textContent = "Chọn ảnh giấy tờ để đánh dấu.";
    else summary.textContent = boxes.length
      ? `${boxes.length} vùng dùng Bicubic.`
      : "Chưa đánh dấu. Studio sẽ dùng Bicubic cho toàn ảnh.";
    list.replaceChildren(...boxes.map((box, i) => {
      const item = document.createElement("li");
      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Sửa";
      edit.setAttribute("aria-label", `Sửa vùng ${i + 1}`);
      edit.disabled = !enabled;
      edit.addEventListener("click", () => {
        stopDrawing();
        editing = i;
        coordinates.value = box.join(", ");
        coordinatePanel.open = true;
        renderPanel();
        showSource();
        coordinates.focus();
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Xóa";
      remove.setAttribute("aria-label", `Xóa vùng ${i + 1}`);
      remove.disabled = !enabled;
      remove.addEventListener("click", () => {
        boxes.splice(i, 1);
        if (editing === i) resetEdit();
        else if (editing !== null && i < editing) editing--;
        renderPanel();
        renderOverlay();
        (list.children[i]?.querySelector("button") ?? draw).focus();
      });
      item.append(`Vùng ${i + 1}`, edit, remove);
      return item;
    }));
  }

  function save(box) {
    if (!enabled || (editing === null && boxes.length >= MAX_REGIONS)) return false;
    const [left, top, right, bottom] = box;
    if (!(0 <= left && left < right && right <= size[0] &&
          0 <= top && top < bottom && bottom <= size[1])) {
      summary.textContent = "Vùng cần nằm trong ảnh và có chiều rộng, chiều cao lớn hơn 0.";
      return false;
    }
    if (editing === null) boxes.push(box);
    else {
      boxes[editing] = box;
      resetEdit();
    }
    if (boxes.length === MAX_REGIONS) stopDrawing();
    renderPanel();
    showSource();
    return true;
  }

  draw.addEventListener("click", () => {
    if (drawing) stopDrawing();
    else drawing = true;
    renderPanel();
    showSource();
  });
  scan.addEventListener("click", requestScan);
  cancel.addEventListener("click", () => {
    resetEdit();
    renderPanel();
    showSource();
    draw.focus();
  });
  add.addEventListener("click", () => {
    const normalized = coordinates.value.trim();
    if (!/^\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+$/.test(normalized)) {
      summary.textContent = "Nhập bốn số nguyên theo thứ tự trái, trên, phải, dưới.";
      return;
    }
    if (save(normalized.split(",").map(Number))) coordinates.value = "";
  });
  coordinates.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      add.click();
    }
  });
  overlay.addEventListener("pointerdown", (event) => {
    if (!drawing || event.button !== 0 || draft) return;
    const start = position(event);
    draft = {pointer: event.pointerId, start, end: start};
    overlay.setPointerCapture(event.pointerId);
    event.preventDefault();
  });
  overlay.addEventListener("pointermove", (event) => {
    if (draft?.pointer !== event.pointerId) return;
    draft.end = position(event);
    renderOverlay();
  });
  overlay.addEventListener("pointerup", (event) => {
    if (draft?.pointer !== event.pointerId) return;
    const end = position(event);
    const start = draft.start;
    draft = undefined;
    if (Math.abs(start[0] - end[0]) >= 1 && Math.abs(start[1] - end[1]) >= 1) {
      save(rectangle(start, end));
    }
    renderOverlay();
  });
  overlay.addEventListener("lostpointercapture", () => { draft = undefined; renderOverlay(); });

  return {
    setImage(inputSize) {
      size = inputSize;
      boxes = [];
      resetEdit();
    },
    hasRegions() {
      return Boolean(boxes.length);
    },
    setSuggestions(suggestions) {
      resetEdit();
      boxes = suggestions;
      renderPanel();
      showSource();
    },
    setMode(selected, busy) {
      panel.hidden = !selected;
      enabled = selected && Boolean(size) && !busy;
      if (!enabled) stopDrawing();
      if (selected) renderPanel();
    },
    view(inputAtActualZoom) {
      overlay.hidden = panel.hidden || !size || !inputAtActualZoom;
      overlay.classList.toggle("drawing", drawing && enabled);
      if (!overlay.hidden) renderOverlay();
      return drawing && enabled;
    },
    stopDrawing() {
      stopDrawing();
      if (!panel.hidden) renderPanel();
    },
    payload() {
      return JSON.stringify({size, boxes});
    },
  };
}
