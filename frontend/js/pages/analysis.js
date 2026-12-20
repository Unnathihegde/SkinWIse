import { router } from "../router.js";
import { ApiError, api, uploadFile } from "../api.js";
import {
  ACCEPTED_IMAGE_EXTENSIONS,
  ACCEPTED_IMAGE_TYPES,
  MAX_UPLOAD_BYTES,
  MAX_UPLOAD_LABEL,
} from "../config.js";
import {
  clear,
  confidencePercent,
  el,
  errorMessage,
  formatDate,
  getParam,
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

  function findingsSection(findings) {
    const section = el("section", { class: "result-section", "aria-label": "Visible findings" });
    section.appendChild(el("h3", { class: "result-section-title", text: "Visible cosmetic findings" }));

    if (!findings.length) {
      section.appendChild(
        el("p", { class: "result-empty", text: "No visible cosmetic findings were flagged in this photo." }),
      );
      return section;
    }

    section.appendChild(
      el("p", { class: "result-caption", text: "Estimated from the photo you uploaded and shown with the model's confidence. This is not a diagnosis." }),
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
      resultsBody.appendChild(findingsSection(findings));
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
    revokePreview();
  });

  if (state.viewingId) {
    await viewSavedAnalysis(state.viewingId);
  } else {
    updateUploadButton();
  }
});
