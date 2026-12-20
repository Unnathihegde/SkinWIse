import { router } from "../router.js";
import { ApiError, api } from "../api.js";
import {
  clear,
  confirmDialog,
  el,
  errorMessage,
  setBusy,
  showFormAlert,
  toast,
} from "../ui.js";

const PERIODS = ["morning", "evening"];

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function humanize(value) {
  return String(value || "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function normalizeProducts(payload) {
  const raw = Array.isArray(payload) ? payload : Array.isArray(payload?.items) ? payload.items : [];
  return raw
    .filter((product) => product && typeof product === "object")
    .map((product) => ({
      id: product.id ?? product.product_id ?? null,
      name: String(product.name || product.product_name || "Unnamed product"),
      brand: String(product.brand || ""),
      category: String(product.category || ""),
    }))
    .filter((product) => product.id !== null && product.id !== undefined);
}

function productIndex(products) {
  return new Map(products.map((product) => [String(product.id), product]));
}

function normalizeSteps(rawSteps, productsById) {
  if (!Array.isArray(rawSteps)) return [];
  return rawSteps
    .filter((step) => step && typeof step === "object")
    .slice()
    .sort((left, right) => Number(left.step_order || 0) - Number(right.step_order || 0))
    .map((step) => {
      const product = productsById.get(String(step.product_id));
      const category = String(step.category || product?.category || "");
      const fallbackName =
        step.product_id !== null && step.product_id !== undefined
          ? `Product #${step.product_id}`
          : humanize(category) || "Step";
      return {
        product_id: step.product_id ?? null,
        name: product ? product.name : fallbackName,
        brand: product ? product.brand : "",
        category,
        note: typeof step.note === "string" ? step.note : "",
        step_id: step.id ?? null,
      };
    });
}

function normalizeRoutines(payload, productsById) {
  const raw = Array.isArray(payload) ? payload : Array.isArray(payload?.items) ? payload.items : [];
  const saved = { morning: [], evening: [] };
  const ids = { morning: null, evening: null };

  // The API may hold more than one routine per period. The list is ordered
  // newest first, so the builder edits the most recent morning/evening routine.
  for (const routine of raw) {
    if (!routine || typeof routine !== "object") continue;
    const period = String(routine.time_of_day || "").toLowerCase();
    if (!PERIODS.includes(period) || ids[period] !== null) continue;
    ids[period] = routine.id ?? null;
    saved[period] = normalizeSteps(routine.steps, productsById);
  }

  return { saved, ids };
}

router.start(async () => {
  const alertBox = document.getElementById("routine-alert");
  const statusText = document.getElementById("routine-status");
  const statusDot = document.getElementById("routine-dot");
  const saveButton = document.getElementById("routine-save");
  const discardButton = document.getElementById("routine-discard");
  const addButtons = {
    morning: document.getElementById("add-morning"),
    evening: document.getElementById("add-evening"),
  };
  const lists = {
    morning: document.getElementById("morning-list"),
    evening: document.getElementById("evening-list"),
  };

  const dialog = document.getElementById("step-dialog");
  const dialogTitle = document.getElementById("step-dialog-title");
  const dialogNote = document.getElementById("step-dialog-note");
  const dialogEmpty = document.getElementById("step-dialog-empty");
  const dialogEmptyText = document.getElementById("step-dialog-empty-text");
  const dialogEmptyClose = document.getElementById("step-empty-close");
  const dialogEmptyLink = dialogEmpty.querySelector("a");
  const stepForm = document.getElementById("step-form");
  const productField = document.getElementById("step-product-field");
  const noteField = document.getElementById("step-note-field");
  const productSelect = document.getElementById("step-product");
  const productError = document.getElementById("step-product-error");
  const noteInput = document.getElementById("step-note");
  const stepCancel = document.getElementById("step-cancel");

  const state = {
    products: [],
    catalogueError: "",
    saved: { morning: [], evening: [] },
    draft: { morning: [], evening: [] },
    routineIds: { morning: null, evening: null },
    loading: true,
    loaded: false,
    saving: false,
    loadError: "",
    period: null,
  };

  function productsById() {
    return productIndex(state.products);
  }

  function isDirty() {
    return JSON.stringify(state.draft) !== JSON.stringify(state.saved);
  }

  function updateControls() {
    const dirty = isDirty();
    const busy = state.loading || state.saving;

    if (state.loading) {
      statusText.textContent = "Loading your routine…";
    } else if (state.saving) {
      statusText.textContent = "Saving your routine…";
    } else if (state.loadError) {
      statusText.textContent = "Couldn't load your routine.";
    } else if (dirty) {
      statusText.textContent = "Unsaved changes";
    } else {
      statusText.textContent = "No unsaved changes";
    }

    statusDot.classList.toggle("is-busy", state.loading || state.saving);
    statusDot.classList.toggle("is-dirty", dirty && !busy && !state.loadError);
    statusDot.classList.toggle("is-error", Boolean(state.loadError) && !state.loading);

    saveButton.disabled = busy || !dirty || Boolean(state.loadError) || !state.loaded;
    discardButton.disabled = busy || !dirty || Boolean(state.loadError) || !state.loaded;
    addButtons.morning.disabled = busy || Boolean(state.loadError) || !state.loaded;
    addButtons.evening.disabled = busy || Boolean(state.loadError) || !state.loaded;
  }

  function renderListLoading(period) {
    clear(lists[period]);
    lists[period].appendChild(
      el("li", { class: "step-empty" },
        el("p", { class: "loading-caption" }, el("span", { class: "spinner", "aria-hidden": "true" }), "Loading steps…"),
      ),
    );
  }

  function renderListError(period) {
    clear(lists[period]);
    lists[period].appendChild(
      el("li", { class: "step-empty" },
        el("p", { text: "This list could not be loaded." }),
      ),
    );
  }

  function makeStepItem(period, step, index, total) {
    const label = step.brand ? `${step.name} — ${step.brand}` : step.name;
    const item = el("li", { class: "step-item" });

    item.appendChild(el("span", { class: "step-order", "aria-hidden": "true", text: String(index + 1).padStart(2, "0") }));

    const main = el("div", { class: "step-main" });
    main.appendChild(el("p", { class: "step-name", text: step.name }));
    if (step.brand || step.category) {
      const metaParts = [step.brand, humanize(step.category)].filter(Boolean);
      main.appendChild(el("p", { class: "step-meta", text: metaParts.join(" · ") }));
    }
    if (step.note) {
      main.appendChild(el("p", { class: "step-note", text: step.note }));
    }
    item.appendChild(main);

    const actions = el("div", { class: "step-actions" });
    const up = el("button", {
      type: "button",
      class: "icon-button",
      "aria-label": `Move ${label} up`,
      title: "Move up",
      text: "↑",
      disabled: state.saving || index === 0,
    });
    up.addEventListener("click", () => moveStep(period, index, -1));

    const down = el("button", {
      type: "button",
      class: "icon-button",
      "aria-label": `Move ${label} down`,
      title: "Move down",
      text: "↓",
      disabled: state.saving || index === total - 1,
    });
    down.addEventListener("click", () => moveStep(period, index, 1));

    const remove = el("button", {
      type: "button",
      class: "btn btn-text btn-small danger-text",
      "aria-label": `Remove ${label}`,
      text: "Remove",
      disabled: state.saving,
    });
    remove.addEventListener("click", () => removeStep(period, index));

    actions.append(up, down, remove);
    item.appendChild(actions);
    return item;
  }

  function renderPeriod(period) {
    const container = lists[period];
    const steps = state.draft[period];
    clear(container);

    if (!steps.length) {
      container.appendChild(
        el("li", { class: "step-empty" },
          el("p", { text: period === "morning" ? "No morning steps yet." : "No evening steps yet." }),
          el("p", { class: "muted small", text: "Choose Add step to pick a product from the SkinWise catalogue." }),
        ),
      );
      return;
    }

    steps.forEach((step, index) => {
      container.appendChild(makeStepItem(period, step, index, steps.length));
    });
  }

  function renderAll() {
    renderPeriod("morning");
    renderPeriod("evening");
    updateControls();
  }

  function moveStep(period, index, delta) {
    if (state.saving || state.loadError) return;
    const steps = state.draft[period];
    const target = index + delta;
    if (target < 0 || target >= steps.length) return;
    const [moved] = steps.splice(index, 1);
    steps.splice(target, 0, moved);
    renderPeriod(period);
    updateControls();
  }

  function removeStep(period, index) {
    if (state.saving || state.loadError) return;
    const steps = state.draft[period];
    if (index < 0 || index >= steps.length) return;
    const [removed] = steps.splice(index, 1);
    renderPeriod(period);
    updateControls();
    toast(`${removed.name} removed from the draft. Save to keep this change.`, "success", 3200);
  }

  function showLoadError(error) {
    state.loadError = errorMessage(error);
    clear(alertBox);
    const alert = el("div", { class: "alert alert-error" },
      el("span", { text: state.loadError }),
      el("button", {
        type: "button",
        class: "btn btn-secondary btn-small",
        text: "Try again",
        onClick: () => loadAll(),
      }),
    );
    alertBox.appendChild(alert);
    renderListError("morning");
    renderListError("evening");
    updateControls();
  }

  async function loadAll() {
    state.loading = true;
    state.loadError = "";
    state.catalogueError = "";
    clear(alertBox);
    renderListLoading("morning");
    renderListLoading("evening");
    updateControls();

    const productsPromise = api
      .get("/products?limit=500")
      .then((payload) => normalizeProducts(payload))
      .catch((error) => {
        state.catalogueError = errorMessage(error);
        return [];
      });

    let routinesPayload;
    try {
      try {
        routinesPayload = await api.get("/routines");
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          routinesPayload = [];
        } else {
          throw error;
        }
      }
      state.products = await productsPromise;
      const normalized = normalizeRoutines(routinesPayload, productsById());
      state.saved = normalized.saved;
      state.draft = clone(state.saved);
      state.routineIds = normalized.ids;
      state.loading = false;
      state.loaded = true;
      renderAll();

      if (state.catalogueError) {
        showFormAlert(
          alertBox,
          `Your routine loaded, but the product catalogue couldn't be loaded: ${state.catalogueError}`,
          "error",
        );
      }
    } catch (error) {
      state.loading = false;
      state.loaded = false;
      state.loadError = errorMessage(error);
      await productsPromise;
      showLoadError(error);
    }
  }

  function openAddDialog(period) {
    if (state.loading || state.saving || state.loadError) return;
    state.period = period;
    dialogTitle.textContent = `Add a ${period} step`;
    dialogNote.textContent = "Choose a product from the SkinWise catalogue. You can add an optional note for yourself.";
    productError.textContent = "";
    noteInput.value = "";
    clear(productSelect);

    if (!state.products.length) {
      dialogEmpty.hidden = false;
      stepForm.hidden = true;
      productField.hidden = true;
      noteField.hidden = true;
      if (state.catalogueError) {
        dialogEmptyText.textContent = `The product catalogue couldn't be loaded: ${state.catalogueError}`;
        dialogEmptyLink.hidden = true;
      } else {
        dialogEmptyText.textContent = "The product catalogue is empty right now, so there is nothing to add yet.";
        dialogEmptyLink.hidden = false;
      }
    } else {
      dialogEmpty.hidden = true;
      stepForm.hidden = false;
      productField.hidden = false;
      noteField.hidden = false;
      const placeholder = el("option", { value: "", text: "Choose a product", disabled: true, selected: true });
      productSelect.appendChild(placeholder);
      for (const product of state.products) {
        const parts = [product.name];
        if (product.brand) parts.push(product.brand);
        if (product.category) parts.push(humanize(product.category));
        productSelect.appendChild(
          el("option", { value: String(product.id), text: parts.join(" · ") }),
        );
      }
    }

    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }

    if (state.products.length) productSelect.focus();
    else stepCancel.focus();
  }

  function closeDialog() {
    if (typeof dialog.close === "function") dialog.close("cancel");
    else dialog.removeAttribute("open");
  }

  for (const period of PERIODS) {
    addButtons[period].addEventListener("click", () => openAddDialog(period));
  }

  stepCancel.addEventListener("click", closeDialog);
  dialogEmptyClose.addEventListener("click", closeDialog);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeDialog();
  });
  dialog.addEventListener("close", () => {
    state.period = null;
  });

  stepForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.period || state.saving) return;

    const selectedValue = productSelect.value;
    if (!selectedValue) {
      productError.textContent = "Choose a product to add.";
      productSelect.focus();
      return;
    }
    productError.textContent = "";

    const product = state.products.find((item) => String(item.id) === selectedValue);
    if (!product) {
      productError.textContent = "That product is no longer available. Choose another.";
      return;
    }
    if (!product.category) {
      productError.textContent = "That product has no category, so it can't be added to a routine.";
      return;
    }

    const note = noteInput.value.trim().slice(0, 140);
    const step = {
      product_id: product.id,
      name: product.name,
      brand: product.brand,
      category: product.category,
      note,
      step_id: null,
    };
    state.draft[state.period].push(step);
    renderPeriod(state.period);
    updateControls();
    closeDialog();
    toast("Step added to the draft. Save the routine to keep it.", "success", 3200);
  });

  function stepsPayload(period) {
    return state.draft[period].map((step) => ({
      product_id: step.product_id ?? null,
      category: step.category,
      note: step.note || null,
    }));
  }

  saveButton.addEventListener("click", async () => {
    if (state.saving || !isDirty() || state.loadError) return;
    clear(alertBox);

    const changedPeriods = PERIODS.filter(
      (period) => JSON.stringify(state.draft[period]) !== JSON.stringify(state.saved[period]),
    );
    if (!changedPeriods.length) return;

    state.saving = true;
    setBusy(saveButton, true, "Saving…");
    updateControls();
    renderPeriod("morning");
    renderPeriod("evening");

    let firstError = null;

    for (const period of changedPeriods) {
      const steps = stepsPayload(period);
      const routineId = state.routineIds[period];
      try {
        let response;
        if (routineId !== null && routineId !== undefined) {
          response = await api.put(
            `/routines/${encodeURIComponent(String(routineId))}`,
            { steps },
          );
        } else if (steps.length) {
          response = await api.post("/routines", { time_of_day: period, steps });
        } else {
          // Nothing exists and nothing was added: there is nothing to create.
          state.saved[period] = [];
          state.draft[period] = [];
          continue;
        }

        const savedRoutine =
          response && typeof response === "object" && response.routine && typeof response.routine === "object"
            ? response.routine
            : response;

        if (savedRoutine && typeof savedRoutine === "object") {
          if (savedRoutine.id !== null && savedRoutine.id !== undefined) {
            state.routineIds[period] = savedRoutine.id;
          }
          state.saved[period] = normalizeSteps(savedRoutine.steps, productsById());
        } else {
          state.saved[period] = clone(state.draft[period]);
        }
        state.draft[period] = clone(state.saved[period]);
      } catch (error) {
        firstError = firstError || error;
        break;
      }
    }

    state.saving = false;
    setBusy(saveButton, false);
    renderAll();

    if (firstError) {
      showFormAlert(alertBox, errorMessage(firstError), "error");
      return;
    }
    toast("Routine saved.", "success");
  });

  discardButton.addEventListener("click", async () => {
    if (state.saving || !isDirty()) return;
    const confirmed = await confirmDialog({
      title: "Discard unsaved changes?",
      message: "Your routine will return to the last saved version. Reordering, added steps, and removals since then will be lost.",
      confirmLabel: "Discard changes",
      danger: true,
    });
    if (!confirmed) return;
    state.draft = clone(state.saved);
    clear(alertBox);
    renderAll();
    toast("Unsaved changes discarded.", "success");
  });

  window.addEventListener("beforeunload", (event) => {
    if (isDirty() && !state.saving) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  await loadAll();
});
