import { router } from "../router.js";
import { ApiError, api, uploadFile } from "../api.js";
import {
  ACCEPTED_IMAGE_EXTENSIONS,
  ACCEPTED_IMAGE_TYPES,
  API_BASE_URL,
  MAX_UPLOAD_BYTES,
  MAX_UPLOAD_LABEL,
} from "../config.js";
import {
  DETECTOR_NAMES,
  clear,
  confidencePercent,
  el,
  errorMessage,
  formatDate,
  getParam,
  normalizeDetections,
  normalizeFindings,
  qualityWarnings,
  renderLoading,
  setBusy,
  statusPill,
  toast,
} from "../ui.js";

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "Size unavailable";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function extensionOf(name) {
  const index = String(name || "").lastIndexOf(".");
  return index >= 0 ? String(name).slice(index).toLowerCase() : "";
}

function isAcceptedFile(file) {
  const type = String(file.type || "").toLowerCase();
  if (type) return ACCEPTED_IMAGE_TYPES.includes(type);
  return ACCEPTED_IMAGE_EXTENSIONS.includes(extensionOf(file.name));
}

function unwrapAnalysis(payload) {
  if (payload && typeof payload === "object" && payload.analysis && typeof payload.analysis === "object") {
    return payload.analysis;
  }
  return payload && typeof payload === "object" ? payload : {};
}

function isInProgress(status) {
  const key = String(status || "").toLowerCase();
  return key === "processing" || key === "pending" || key === "queued";
}

function analysisErrorText(analysis) {
  const raw = analysis?.error ?? analysis?.error_message ?? analysis?.message ?? analysis?.detail;
  if (typeof raw === "string" && raw.trim()) return raw.trim();
  if (raw && typeof raw === "object") {
    const text = raw.message || raw.detail || raw.msg;
    if (typeof text === "string" && text.trim()) return text.trim();
  }
  return "";
}

const MAX_POLLS = 40;
const POLL_INTERVAL_MS = 2500;

const DETECTOR_COPY = {
  acne: {
    shortLabel: "Acne",
    boxLabel: "Possible pimple",
    legendLabel: "Possible pimple (acne)",
    className: "acne",
    stroke: "#b4433a",
    fill: "rgba(180, 67, 58, 0.16)",
    countText: (count) =>
      `${count} possible acne ${count === 1 ? "spot" : "spots"} found`,
  },
  dark_circle: {
    shortLabel: "Dark-circle",
    boxLabel: "Possible dark circle",
    legendLabel: "Possible dark circle",
    className: "dark-circle",
    stroke: "#3c6fa6",
    fill: "rgba(60, 111, 166, 0.16)",
    countText: (count) =>
      `${count} possible dark ${count === 1 ? "circle" : "circles"} found`,
  },
};

function storedImageUrl(analysis) {
  const raw = typeof analysis?.image_url === "string" ? analysis.image_url.trim() : "";
  if (!raw) return "";
  if (/^https?:\/\//i.test(raw)) return raw;
  return `${API_BASE_URL}${raw.startsWith("/") ? raw : `/${raw}`}`;
}

function createDetectionOverlay({ image, canvas, boxes }) {
  const context = canvas.getContext ? canvas.getContext("2d") : null;
  let destroyed = false;
  let frame = 0;
  let resizeObserver = null;
  const state = { visible: true, threshold: 30 };

  function visibleBoxes() {
    if (!state.visible) return [];
    const minimum = state.threshold / 100;
    return boxes.filter((box) => box.confidence + 1e-9 >= minimum);
  }

  function draw() {
    if (destroyed || !context) return;
    const width = image.clientWidth;
    const height = image.clientHeight;
    if (!width || !height) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 3);
    const pixelWidth = Math.max(1, Math.round(width * dpr));
    const pixelHeight = Math.max(1, Math.round(height * dpr));
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;

    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    context.clearRect(0, 0, width, height);

    for (const box of visibleBoxes()) {
      const copy = DETECTOR_COPY[box.label];
      if (!copy) continue;
      const bx = box.x * width;
      const by = box.y * height;
      const bw = Math.max(1, box.w * width);
      const bh = Math.max(1, box.h * height);

      context.fillStyle = copy.fill;
      context.fillRect(bx, by, bw, bh);
      context.lineWidth = 2;
      context.strokeStyle = copy.stroke;
      context.strokeRect(bx + 1, by + 1, Math.max(0, bw - 2), Math.max(0, bh - 2));

      const percent = Math.round(box.confidence * 100);
      const text = `${copy.boxLabel} ${percent}%`;
      context.font = "600 11px Inter, system-ui, sans-serif";
      const labelWidth = Math.ceil(context.measureText(text).width) + 8;
      const labelHeight = 16;
      const labelX = Math.min(Math.max(0, bx), Math.max(0, width - labelWidth));
      let labelY = by - labelHeight - 2;
      if (labelY < 0) labelY = Math.min(Math.max(0, height - labelHeight), by + 2);

      context.fillStyle = copy.stroke;
      context.fillRect(labelX, labelY, labelWidth, labelHeight);
      context.fillStyle = "#fffdf8";
      context.textBaseline = "middle";
      context.fillText(text, labelX + 4, labelY + labelHeight / 2 + 0.5);
    }
  }

  function scheduleDraw() {
    if (destroyed || frame) return;
    frame = window.requestAnimationFrame(() => {
      frame = 0;
      draw();
    });
  }

  const handleResize = () => scheduleDraw();
  image.addEventListener("load", handleResize);
  window.addEventListener("resize", handleResize);
  window.addEventListener("orientationchange", handleResize);
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(image);
  }
  if (image.complete && image.naturalWidth > 0) scheduleDraw();

  return {
    setVisible(value) {
      state.visible = Boolean(value);
      scheduleDraw();
    },
    setThreshold(value) {
      const numeric = Number(value);
      state.threshold = Number.isFinite(numeric) ? Math.max(0, Math.min(100, numeric)) : 0;
      scheduleDraw();
    },
    visibleCount() {
      return visibleBoxes().length;
    },
    redraw: scheduleDraw,
    destroy() {
      if (destroyed) return;
      destroyed = true;
      if (frame) window.cancelAnimationFrame(frame);
      if (resizeObserver) resizeObserver.disconnect();
      image.removeEventListener("load", handleResize);
      window.removeEventListener("resize", handleResize);
      window.removeEventListener("orientationchange", handleResize);
    },
  };
}

router.start(async () => {
  const uploadCard = document.getElementById("upload-card");
  const savedMode = document.getElementById("saved-mode");
  const form = document.getElementById("upload-form");
  const dropzone = document.getElementById("dropzone");
  const chooseButton = document.getElementById("choose-photo");
  const fileInput = document.getElementById("file-input");
  const fileError = document.getElementById("file-error");
  const preview = document.getElementById("preview");
  const previewImage = document.getElementById("preview-image");
  const previewName = document.getElementById("preview-name");
  const previewSize = document.getElementById("preview-size");
  const clearButton = document.getElementById("clear-file");
  const progressWrap = document.getElementById("upload-progress");
  const progressTrack = document.getElementById("progress-track");
  const progressFill = document.getElementById("progress-fill");
  const progressLabel = document.getElementById("progress-label");
  const progressValue = document.getElementById("progress-value");
  const uploadStatus = document.getElementById("upload-status");
  const uploadSubmit = document.getElementById("upload-submit");
  const resultsBody = document.getElementById("results-body");
  const resultStatus = document.getElementById("result-status");

  const state = {
    file: null,
    previewUrl: "",
    uploading: false,
    pollTimer: null,
    pollCount: 0,
    pollId: null,
    viewingId: getParam("id"),
  };

  function setFileError(message) {
    fileError.textContent = message || "";
    dropzone.classList.toggle("is-invalid", Boolean(message));
  }

  function updateUploadButton() {
    uploadSubmit.disabled = state.uploading || !state.file;
  }

  function setControlsDisabled(disabled) {
    state.uploading = disabled;
    chooseButton.disabled = disabled;
    clearButton.disabled = disabled;
    fileInput.disabled = disabled;
    dropzone.classList.toggle("is-disabled", disabled);
    dropzone.setAttribute("aria-disabled", String(disabled));
    updateUploadButton();
  }

  function revokePreview() {
    if (state.previewUrl) {
      URL.revokeObjectURL(state.previewUrl);
      state.previewUrl = "";
    }
  }

  function clearSelection() {
    revokePreview();
    state.file = null;
    fileInput.value = "";
    preview.hidden = true;
    previewImage.removeAttribute("src");
    previewImage.alt = "Selected photo preview";
    previewName.textContent = "";
    previewSize.textContent = "";
    setFileError("");
    updateUploadButton();
  }

  function acceptFile(file) {
    if (state.uploading) return;
    setFileError("");

    if (!file) return;

    if (!isAcceptedFile(file)) {
      setFileError("That file type isn't supported. Choose a JPG, PNG, or WebP image.");
      return;
    }
    if (!Number.isFinite(file.size) || file.size === 0) {
      setFileError("That file is empty. Choose another photo.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setFileError(`That photo is ${formatBytes(file.size)}. The maximum size is ${MAX_UPLOAD_LABEL}.`);
      return;
    }

    revokePreview();
    state.file = file;
    state.previewUrl = URL.createObjectURL(file);

    previewImage.alt = `Preview of ${file.name || "selected photo"}`;
    previewImage.onerror = () => {
      setFileError("That image couldn't be previewed. It may be damaged — choose another photo.");
      clearSelection();
    };
    previewImage.src = state.previewUrl;
    previewName.textContent = file.name || "Selected photo";
    previewSize.textContent = `${formatBytes(file.size)} · ${file.type || "image"}`;
    preview.hidden = false;
    uploadStatus.textContent = "Photo ready to upload.";
    updateUploadButton();
  }

  chooseButton.addEventListener("click", (event) => {
    event.stopPropagation();
    if (!state.uploading) fileInput.click();
  });

  dropzone.addEventListener("click", (event) => {
    if (state.uploading || event.target.closest("button")) return;
    fileInput.click();
  });

  dropzone.addEventListener("keydown", (event) => {
    if (event.target !== dropzone) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (!state.uploading) fileInput.click();
    }
  });

  fileInput.addEventListener("change", () => {
    acceptFile(fileInput.files && fileInput.files[0]);
  });

  let dragDepth = 0;
  dropzone.addEventListener("dragenter", (event) => {
    event.preventDefault();
    if (state.uploading) return;
    dragDepth += 1;
    dropzone.classList.add("is-dragover");
  });
  dropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = state.uploading ? "none" : "copy";
  });
  dropzone.addEventListener("dragleave", (event) => {
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dropzone.classList.remove("is-dragover");
  });
  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    dragDepth = 0;
    dropzone.classList.remove("is-dragover");
    if (state.uploading) return;
    const file = event.dataTransfer?.files?.[0];
    if (file) acceptFile(file);
  });

  // Stop the browser from navigating when a file is dropped outside the zone.
  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("drop", (event) => event.preventDefault());

  clearButton.addEventListener("click", () => {
    if (state.uploading) return;
    clearSelection();
    uploadStatus.textContent = "";
  });

  function setProgress(percent) {
    progressWrap.hidden = false;
    if (percent === null) {
      progressTrack.classList.add("is-indeterminate");
      progressTrack.removeAttribute("aria-valuenow");
      progressFill.style.width = "40%";
      progressLabel.textContent = "Uploading photo…";
      progressValue.textContent = "…";
      return;
    }
    progressTrack.classList.remove("is-indeterminate");
    const value = Math.max(0, Math.min(100, Math.round(percent)));
    progressFill.style.width = `${value}%`;
    progressTrack.setAttribute("aria-valuenow", String(value));
    progressValue.textContent = `${value}%`;
    progressLabel.textContent = value >= 100 ? "Upload complete — checking the photo…" : "Uploading photo…";
  }

  function hideProgress() {
    progressWrap.hidden = true;
    progressTrack.classList.remove("is-indeterminate");
    progressFill.style.width = "0%";
    progressTrack.setAttribute("aria-valuenow", "0");
    progressValue.textContent = "0%";
  }

  let activeOverlay = null;

  function destroyOverlay() {
    if (activeOverlay) {
      activeOverlay.destroy();
      activeOverlay = null;
    }
  }

  function stopPolling() {
    if (state.pollTimer) {
      window.clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
    state.pollId = null;
  }

  function appendLimitation(container, analysis) {
    if (typeof analysis.limitation_notice === "string" && analysis.limitation_notice.trim()) {
      container.appendChild(
        el("p", { class: "result-limitation muted small", text: analysis.limitation_notice.trim() }),
      );
    }
  }

  function warningsSection(warnings) {
    const section = el("section", { class: "result-section", "aria-label": "Quality warnings" });
    section.appendChild(el("h3", { class: "result-section-title", text: "Quality warnings" }));
    if (!warnings.length) {
      section.appendChild(el("p", { class: "muted", text: "No quality warnings were reported for this photo." }));
      return section;
    }
    const list = el("ul", { class: "warning-list" });
    for (const warning of warnings) {
      list.appendChild(el("li", { class: "warning-item" }, el("span", { class: "warning-dot", "aria-hidden": "true" }), el("span", { text: warning })));
    }
    section.appendChild(list);
    return section;
  }

  function detectionStatusList(detections) {
    const list = el("ul", { class: "detection-model-status", "aria-label": "Detector model status" });
    for (const name of DETECTOR_NAMES) {
      const copy = DETECTOR_COPY[name];
      const status = detections.detectors[name]?.status || "unavailable";
      list.appendChild(
        el("li", { class: `detection-model detection-model-${status}` },
          el("span", { class: `legend-swatch ${copy.className}`, "aria-hidden": "true" }),
          el("span", { text: `${copy.shortLabel} detector: ${status}` }),
        ),
      );
    }
    return list;
  }

  function detectionsSection(detections, analysis) {
    const section = el("section", {
      class: "result-section detection-section",
      "aria-label": "Possible spot detections",
    });
    section.appendChild(el("h3", { class: "result-section-title", text: "Possible spots in your photo" }));
    section.appendChild(
      el("p", {
        class: "result-caption",
        text: "Boxes mark possible visible spots estimated from this photo. They are cosmetic estimates only.",
      }),
    );

    const availableNames = DETECTOR_NAMES.filter(
      (name) => detections.detectors[name]?.status === "available",
    );
    if (detections.status === "unavailable") {
      section.appendChild(
        el("div", { class: "detection-unavailable", role: "status" },
          el("p", {
            class: "result-message",
            text: detections.message || "Detection models are not available. No boxes were drawn.",
          }),
          el("p", {
            class: "result-caption",
            text: "No boxes were substituted. Boxes appear only when a detector model is available.",
          }),
        ),
      );
      section.appendChild(detectionStatusList(detections));
      return section;
    }

    const unavailableNames = DETECTOR_NAMES.filter(
      (name) => detections.detectors[name]?.status !== "available",
    );
    if (unavailableNames.length) {
      const names = unavailableNames.map((name) => DETECTOR_COPY[name].shortLabel);
      const verb = names.length === 1 ? "detector is" : "detectors are";
      section.appendChild(
        el("p", {
          class: "detection-unavailable",
          role: "status",
          text: `${names.join(" and ")} ${verb} unavailable. Boxes are shown only for available detectors.`,
        }),
      );
    }
    section.appendChild(detectionStatusList(detections));

    const counts = el("div", { class: "detection-counts", "aria-live": "polite" });
    for (const name of availableNames) {
      const count = detections.counts[name] ?? 0;
      counts.appendChild(
        el("p", {
          class: "detection-count",
          text: DETECTOR_COPY[name].countText(count),
        }),
      );
    }
    section.appendChild(counts);

    if (!detections.boxes.length) {
      section.appendChild(
        el("p", {
          class: "result-empty",
          text: "No possible spots were flagged above the detection confidence threshold.",
        }),
      );
      return section;
    }

    const imageUrl = storedImageUrl(analysis);
    if (!imageUrl) {
      section.appendChild(
        el("p", {
          class: "detection-unavailable",
          text: "The stored photo URL is unavailable, so boxes cannot be drawn over the image.",
        }),
      );
      return section;
    }

    const figure = el("figure", { class: "detection-figure" });
    const stage = el("div", { class: "detection-stage" });
    const image = el("img", {
      class: "detection-image",
      src: imageUrl,
      alt: "Your uploaded photo with possible spot boxes",
    });
    const canvas = el("canvas", { class: "detection-canvas", "aria-hidden": "true" });
    stage.append(image, canvas);
    figure.appendChild(stage);
    figure.appendChild(
      el("figcaption", {
        class: "result-caption",
        text: "Boxes mark possible spots estimated from this photo. Confidence labels are estimates.",
      }),
    );

    const controls = el("div", { class: "detection-controls" });
    const toggleId = `boxes-toggle-${analysis.id ?? "current"}`;
    const toggle = el("input", { type: "checkbox", id: toggleId, checked: true });
    const toggleLabel = el("label", { class: "detection-toggle", for: toggleId },
      toggle,
      el("span", { text: "Show boxes" }),
    );
    const sliderId = `confidence-slider-${analysis.id ?? "current"}`;
    const slider = el("input", {
      type: "range",
      id: sliderId,
      class: "detection-slider",
      min: "0",
      max: "100",
      step: "1",
      value: "30",
    });
    const sliderValue = el("span", { class: "detection-slider-value", text: "30%" });
    const sliderLabel = el("label", { class: "detection-slider-wrap", for: sliderId },
      el("span", { text: "Minimum confidence" }),
      slider,
      sliderValue,
    );
    controls.append(toggleLabel, sliderLabel);

    const legend = el("ul", { class: "detection-legend", "aria-label": "Box colours" });
    for (const name of availableNames) {
      const copy = DETECTOR_COPY[name];
      legend.appendChild(
        el("li", { class: "detection-legend-item" },
          el("span", { class: `legend-swatch ${copy.className}`, "aria-hidden": "true" }),
          el("span", { text: copy.legendLabel }),
        ),
      );
    }

    const filterNote = el("p", {
      class: "detection-filter-note muted small",
      role: "status",
      "aria-live": "polite",
    });
    const overlay = createDetectionOverlay({ image, canvas, boxes: detections.boxes });
    activeOverlay = overlay;

    function updateFilterNote() {
      const total = detections.boxes.length;
      const threshold = Number(slider.value);
      if (!toggle.checked) {
        filterNote.textContent = "Boxes are hidden. Counts still show all returned boxes.";
        return;
      }
      const visible = overlay.visibleCount();
      if (!visible) {
        filterNote.textContent = `No boxes at or above ${threshold}% confidence.`;
        return;
      }
      if (visible < total) {
        filterNote.textContent = `Showing ${visible} of ${total} boxes at ${threshold}% confidence or higher.`;
        return;
      }
      filterNote.textContent = `Showing all ${total} ${total === 1 ? "box" : "boxes"} at ${threshold}% confidence or higher.`;
    }

    toggle.addEventListener("change", () => {
      overlay.setVisible(toggle.checked);
      updateFilterNote();
    });
    slider.addEventListener("input", () => {
      const value = Number(slider.value);
      sliderValue.textContent = `${value}%`;
      overlay.setThreshold(value);
      updateFilterNote();
    });
    image.addEventListener("error", () => {
      filterNote.textContent = "The stored photo could not be loaded, so boxes cannot be drawn.";
    });

    section.append(figure, controls, legend, filterNote);
    updateFilterNote();
    return section;
  }

  function wrapExperimentalClassifier(section) {
    const details = el("details", {
      class: "result-section classifier-experimental",
      "aria-label": "Experimental skin-concern classifier",
    });
    details.appendChild(
      el("summary", {
        class: "result-section-title",
        text: "Experimental: skin-concern classifier",
      }),
    );
    details.appendChild(
      el("p", {
        class: "result-caption",
        text: "Experimental only and not used for the main result. The SCIN classifier is weak (acne precision about 0.37 on its test set), so classifier estimates are collapsed here.",
      }),
    );
    details.appendChild(section);
    return details;
  }

  function classifierUnavailableSection() {
    const section = el("section", {
      class: "result-section",
      "aria-label": "Optional skin-concern classifier",
    });
    section.appendChild(el("h3", { class: "result-section-title", text: "Optional skin-concern classifier" }));
    section.appendChild(
      el("p", {
        class: "result-empty",
        text: "The optional skin-concern classifier isn't available for this analysis. No classifier findings were produced.",
      }),
    );
    return section;
  }

  function findingsSection(findings) {
    const section = el("section", { class: "result-section", "aria-label": "Optional skin-concern classifier" });
    section.appendChild(el("h3", { class: "result-section-title", text: "Optional skin-concern classifier" }));

    if (!findings.length) {
      section.appendChild(
        el("p", { class: "result-empty", text: "No visible cosmetic findings were flagged by the classifier in this photo." }),
      );
      return section;
    }

    section.appendChild(
      el("p", { class: "result-caption", text: "Classifier estimates are separate from the possible spot boxes. This is not a diagnosis." }),
    );

    const list = el("ul", { class: "finding-list" });
    for (const finding of findings) {
      const percent = confidencePercent(finding.confidence);
      const item = el("li", { class: "finding-item" });

      const top = el("div", { class: "finding-top" },
        el("span", { class: "finding-label", text: finding.label }),
      );
      if (percent === null) {
        top.appendChild(el("span", { class: "finding-confidence muted", text: "Confidence not reported" }));
      } else {
        top.appendChild(el("span", { class: "finding-confidence", text: `${percent}%` }));
      }
      item.appendChild(top);

      if (percent !== null) {
        const track = el("div", {
          class: "confidence-track",
          role: "meter",
          "aria-label": `${finding.label} confidence`,
          "aria-valuemin": "0",
          "aria-valuemax": "100",
          "aria-valuenow": String(percent),
        });
        const fill = el("div", { class: "confidence-fill" });
        fill.style.width = `${percent}%`;
        track.appendChild(fill);
        item.appendChild(track);
      }

      if (finding.region) {
        item.appendChild(el("span", { class: "finding-region", text: finding.region }));
      }
      list.appendChild(item);
    }
    section.appendChild(list);
    return section;
  }

  function resultActions({ includeRecommendations = true } = {}) {
    const actions = el("div", { class: "result-actions" });
    if (includeRecommendations) {
      actions.appendChild(el("a", { class: "btn btn-primary", href: "recommendations.html", text: "View recommendations" }));
    }
    actions.appendChild(el("a", { class: "btn btn-secondary", href: "routine.html", text: "Build a routine" }));
    actions.appendChild(el("a", { class: "btn btn-text", href: "history.html", text: "Back to history" }));
    return actions;
  }

  function renderAnalysis(rawAnalysis) {
    const analysis = unwrapAnalysis(rawAnalysis);
    const status = String(analysis.status || "").toLowerCase();
    const warnings = qualityWarnings(analysis);
    const detections = normalizeDetections(analysis);

    destroyOverlay();
    clear(resultsBody);
    clear(resultStatus);
    resultStatus.appendChild(statusPill(status));

    const meta = el("p", { class: "result-date", text: `Recorded ${formatDate(analysis.created_at)}` });
    resultsBody.appendChild(meta);

    if (isInProgress(status)) {
      resultsBody.appendChild(
        el("div", { class: "result-notice result-progress" },
          el("p", { class: "loading-caption" }, el("span", { class: "spinner", "aria-hidden": "true" }), "The analysis is still running."),
          el("p", { class: "result-caption", text: "This page will update automatically when the result is ready." }),
        ),
      );
      if (warnings.length) resultsBody.appendChild(warningsSection(warnings));
      return;
    }

    if (status === "model_unavailable") {
      resultsBody.appendChild(
        el("div", { class: "result-notice result-unavailable" },
          el("p", {
            class: "result-message",
            text: "The analysis model isn't available yet. Quality checks ran, but no skin analysis was produced.",
          }),
          el("p", {
            class: "result-caption",
            text: "Nothing was estimated or substituted in place of the model's output.",
          }),
        ),
      );
      resultsBody.appendChild(detectionsSection(detections, analysis));
      resultsBody.appendChild(warningsSection(warnings));
      appendLimitation(resultsBody, analysis);
      resultsBody.appendChild(resultActions({ includeRecommendations: false }));
      return;
    }

    if (status === "failed" || status === "error") {
      const reason = analysisErrorText(analysis);
      resultsBody.appendChild(
        el("div", { class: "result-notice result-failed" },
          el("p", { class: "result-message", text: "The analysis didn't complete." }),
          el("p", {
            class: "result-caption",
            text: reason || "The server did not provide a reason. You can try uploading the photo again.",
          }),
        ),
      );
      if (warnings.length) resultsBody.appendChild(warningsSection(warnings));
      appendLimitation(resultsBody, analysis);
      resultsBody.appendChild(resultActions({ includeRecommendations: false }));
      return;
    }

    if (status === "completed" || status === "complete" || status === "done") {
      const findings = normalizeFindings(analysis);
      resultsBody.appendChild(detectionsSection(detections, analysis));
      const classifier = analysis.classifier && typeof analysis.classifier === "object"
        ? analysis.classifier
        : null;
      const classifierUnavailable = classifier
        && String(classifier.status || "").toLowerCase() !== "available";
      if (classifierUnavailable && !findings.length) {
        resultsBody.appendChild(wrapExperimentalClassifier(classifierUnavailableSection()));
      } else {
        resultsBody.appendChild(wrapExperimentalClassifier(findingsSection(findings)));
      }
      if (warnings.length) resultsBody.appendChild(warningsSection(warnings));
      appendLimitation(resultsBody, analysis);
      resultsBody.appendChild(resultActions());
      return;
    }

    resultsBody.appendChild(
      el("div", { class: "result-notice" },
        el("p", {
          class: "result-message",
          text: "The server returned a result SkinWise doesn't recognise.",
        }),
        el("p", { class: "result-caption", text: "No interpretation has been guessed. Try again or open your history." }),
      ),
    );
    if (warnings.length) resultsBody.appendChild(warningsSection(warnings));
    appendLimitation(resultsBody, analysis);
    resultsBody.appendChild(resultActions({ includeRecommendations: false }));
  }

  function renderResultError(error, retry) {
    destroyOverlay();
    clear(resultsBody);
    clear(resultStatus);
    const card = el("div", { class: "result-notice result-failed" },
      el("p", { class: "result-message", text: "We couldn't load a result." }),
      el("p", { class: "result-caption", text: errorMessage(error) }),
      el("div", { class: "result-actions" },
        el("button", {
          type: "button",
          class: "btn btn-secondary",
          text: "Try again",
          onClick: retry,
        }),
        el("a", { class: "btn btn-text", href: "history.html", text: "Back to history" }),
      ),
    );
    resultsBody.appendChild(card);
  }

  async function fetchAnalysis(id) {
    const payload = await api.get(`/analysis/${encodeURIComponent(id)}`);
    return unwrapAnalysis(payload);
  }

  function startPolling(id) {
    stopPolling();
    state.pollId = id;
    state.pollCount = 0;

    const tick = async () => {
      if (state.pollId !== id) return;
      state.pollCount += 1;
      if (state.pollCount > MAX_POLLS) {
        renderResultError(
          new ApiError("This is taking longer than expected. Your analysis may still finish — check again in a moment."),
          () => viewSavedAnalysis(id),
        );
        return;
      }
      try {
        const analysis = await fetchAnalysis(id);
        if (state.pollId !== id) return;
        if (isInProgress(analysis.status)) {
          renderAnalysis(analysis);
          state.pollTimer = window.setTimeout(tick, POLL_INTERVAL_MS);
        } else {
          stopPolling();
          renderAnalysis(analysis);
          toast("Analysis finished.", "success");
        }
      } catch (error) {
        if (state.pollId !== id) return;
        if (error instanceof ApiError && error.status === 404) {
          stopPolling();
          renderResultError(new ApiError("That analysis could not be found."), () => viewSavedAnalysis(id));
          return;
        }
        // Network blips: keep trying a couple of times before giving up.
        if (state.pollCount < MAX_POLLS - 3) {
          state.pollTimer = window.setTimeout(tick, POLL_INTERVAL_MS);
        } else {
          stopPolling();
          renderResultError(error, () => viewSavedAnalysis(id));
        }
      }
    };

    state.pollTimer = window.setTimeout(tick, POLL_INTERVAL_MS);
  }

  async function viewSavedAnalysis(id) {
    destroyOverlay();
    savedMode.hidden = false;
    uploadCard.hidden = true;
    clear(resultStatus);
    renderLoading(resultsBody, "Loading your saved analysis…", 3);
    try {
      const analysis = await fetchAnalysis(id);
      state.viewingId = id;
      renderAnalysis(analysis);
      if (isInProgress(analysis.status)) startPolling(id);
    } catch (error) {
      renderResultError(error, () => viewSavedAnalysis(id));
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (state.uploading) return;

    if (!state.file) {
      setFileError("Choose a photo before analyzing.");
      chooseButton.focus();
      return;
    }

    stopPolling();
    destroyOverlay();
    setFileError("");
    setControlsDisabled(true);
    hideProgress();
    setProgress(0);
    uploadStatus.textContent = "Uploading your photo…";
    clear(resultStatus);
    renderLoading(resultsBody, "Uploading and checking your photo…", 2);

    const file = state.file;

    try {
      const response = await uploadFile("/analysis", file, {
        fieldName: "image",
        onProgress: (percent) => setProgress(percent),
      });

      hideProgress();
      uploadStatus.textContent = "";
      setControlsDisabled(false);

      const analysis = unwrapAnalysis(response);
      renderAnalysis(analysis);

      if (isInProgress(analysis.status) && analysis.id) {
        toast("Photo uploaded. The analysis is still running.", "success");
        startPolling(String(analysis.id));
      } else if (String(analysis.status || "").toLowerCase() === "model_unavailable") {
        uploadStatus.textContent = "Upload complete. Quality checks ran; the analysis model is not available.";
      } else {
        uploadStatus.textContent = "Upload complete.";
      }
    } catch (error) {
      hideProgress();
      uploadStatus.textContent = "";
      setControlsDisabled(false);

      if (error instanceof ApiError && error.kind === "aborted") {
        renderResultError(new ApiError("The upload was cancelled."), () => form.requestSubmit());
        return;
      }
      renderResultError(error, () => form.requestSubmit());
    }
  });

  window.addEventListener("beforeunload", () => {
    stopPolling();
    destroyOverlay();
    revokePreview();
  });

  if (state.viewingId) {
    await viewSavedAnalysis(state.viewingId);
  } else {
    updateUploadButton();
  }
});
