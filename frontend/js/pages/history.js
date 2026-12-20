import { router } from "../router.js";
import { api } from "../api.js";
import {
  clear,
  confirmDialog,
  el,
  emptyState,
  errorMessage,
  formatDate,
  normalizeFindings,
  qualityWarnings,
  renderLoading,
  setBusy,
  statusInfo,
  statusPill,
  toast,
} from "../ui.js";

const PAGE_LIMIT = 20;

function normalizeStatus(status) {
  const key = String(status || "").toLowerCase();
  if (key === "complete" || key === "done") return "completed";
  if (key === "error") return "failed";
  if (key === "pending" || key === "queued") return "processing";
  return key || "unknown";
}

function extractPage(payload) {
  // The backend returns the full list from GET /analysis as a JSON array.
  if (Array.isArray(payload)) return { items: payload, total: payload.length };
  if (payload && typeof payload === "object") {
    const items = Array.isArray(payload.items) ? payload.items : [];
    const total = typeof payload.total === "number" ? payload.total : null;
    return { items, total };
  }
  return { items: [], total: null };
}

router.start(() => {
  const list = document.getElementById("history-list");
  const alertBox = document.getElementById("history-alert");
  const filters = document.getElementById("history-filters");
  const loadMoreButton = document.getElementById("history-load-more");
  const filterButtons = Array.from(filters.querySelectorAll("[data-filter]"));

  const state = {
    items: [],
    offset: 0,
    total: null,
    filter: "all",
    loading: false,
    loadedOnce: false,
  };

  function visibleItems() {
    if (state.filter === "all") return state.items;
    return state.items.filter((item) => normalizeStatus(item.status) === state.filter);
  }

  function hasMore() {
    if (state.total !== null) return state.offset < state.total;
    return state.loadedOnce && state.items.length > 0 && state.items.length % PAGE_LIMIT === 0;
  }

  function updateFilters() {
    filters.hidden = state.items.length === 0;
    for (const button of filterButtons) {
      const active = button.dataset.filter === state.filter;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    loadMoreButton.hidden = !hasMore();
  }

  function findingSummary(analysis) {
    const status = normalizeStatus(analysis.status);
    if (status === "model_unavailable") {
      return "The analysis model isn't available yet. Quality checks ran, but no skin analysis was produced.";
    }
    if (status === "failed") return "This analysis did not complete.";
    if (status === "processing") return "This analysis is still in progress.";
    const findings = normalizeFindings(analysis);
    if (!findings.length) return "No visible cosmetic findings were flagged.";
    const labels = findings.slice(0, 3).map((finding) => finding.label);
    const suffix = findings.length > 3 ? ` +${findings.length - 3} more` : "";
    return `${labels.join(", ")}${suffix}`;
  }

  function deleteButtonFor(analysis) {
    const button = el("button", {
      type: "button",
      class: "btn btn-secondary btn-small btn-danger-outline",
      text: "Delete",
    });
    button.addEventListener("click", async () => {
      const confirmed = await confirmDialog({
        title: "Delete this analysis?",
        message: "This permanently removes the analysis and its stored image. It cannot be undone.",
        confirmLabel: "Delete analysis",
        danger: true,
      });
      if (!confirmed) return;

      setBusy(button, true, "Deleting…");
      try {
        await api.delete(`/analysis/${encodeURIComponent(String(analysis.id))}`);
        const index = state.items.findIndex((item) => String(item.id) === String(analysis.id));
        if (index >= 0) state.items.splice(index, 1);
        state.offset = Math.max(0, state.offset - 1);
        if (state.total !== null) state.total = Math.max(0, state.total - 1);
        toast("Analysis deleted.", "success");
        render();
      } catch (error) {
        setBusy(button, false);
        toast(errorMessage(error), "error");
      }
    });
    return button;
  }

  function renderItem(analysis) {
    const status = normalizeStatus(analysis.status);
    const warnings = qualityWarnings(analysis);
    const findings = normalizeFindings(analysis);

    const item = el("article", { class: "history-item" });

    const top = el("div", { class: "history-top" });
    top.append(statusPill(status));
    top.appendChild(el("span", { class: "muted small", text: formatDate(analysis.created_at) }));
    item.appendChild(top);

    item.appendChild(el("h2", { class: "history-summary", text: findingSummary(analysis) }));

    const meta = el("div", { class: "history-meta" });
    if (status === "completed") {
      meta.appendChild(
        el("span", {
          text: `${findings.length} ${findings.length === 1 ? "finding" : "findings"}`,
        }),
      );
    }
    if (warnings.length) {
      meta.appendChild(
        el("span", {
          text: `${warnings.length} quality ${warnings.length === 1 ? "warning" : "warnings"}`,
        }),
      );
    }
    if (meta.childNodes.length) item.appendChild(meta);

    const actions = el("div", { class: "history-actions" });
    if (analysis.id !== null && analysis.id !== undefined) {
      actions.appendChild(
        el("a", {
          class: "btn btn-secondary btn-small",
          href: `analysis.html?id=${encodeURIComponent(String(analysis.id))}`,
          text: "Open analysis",
        }),
      );
      actions.appendChild(deleteButtonFor(analysis));
    }
    item.appendChild(actions);

    return item;
  }

  function renderError(error) {
    clear(list);
    list.appendChild(
      el("div", { class: "state-card state-error" },
        el("p", { class: "state-message", text: errorMessage(error) }),
        el("button", {
          type: "button",
          class: "btn btn-primary",
          text: "Try again",
          onClick: () => loadPage({ reset: true }),
        }),
      ),
    );
  }

  function render() {
    clear(list);
    updateFilters();

    if (!state.items.length) {
      list.appendChild(
        emptyState({
          title: "No analyses yet",
          message: "When you upload a photo, your result will be saved here so you can reopen or delete it.",
          actionLabel: "Start an analysis",
          actionHref: "analysis.html",
        }),
      );
      return;
    }

    const visible = visibleItems();
    list.appendChild(
      el("p", {
        class: "muted small history-count",
        text: `Showing ${visible.length} of ${state.total !== null ? state.total : state.items.length} ${visible.length === 1 ? "analysis" : "analyses"}.`,
      }),
    );

    if (!visible.length) {
      list.appendChild(
        emptyState({
          title: "Nothing matches this filter",
          message: "You can show all analyses again.",
          actionLabel: "Show all",
          onAction: () => {
            state.filter = "all";
            render();
          },
        }),
      );
      return;
    }

    const container = el("div", { class: "history-items" });
    for (const analysis of visible) {
      container.appendChild(renderItem(analysis));
    }
    list.appendChild(container);
  }

  async function loadPage({ reset = false } = {}) {
    if (state.loading) return;
    state.loading = true;
    clear(alertBox);

    if (reset) {
      state.offset = 0;
      state.total = null;
      state.loadedOnce = false;
      renderLoading(list, "Loading your analyses…", 3);
      loadMoreButton.hidden = true;
    } else {
      setBusy(loadMoreButton, true, "Loading…");
    }

    try {
      const payload = await api.get("/analysis");
      const page = extractPage(payload);

      if (reset) state.items = page.items;
      else state.items.push(...page.items);

      state.offset += page.items.length;
      state.total = page.total;
      state.loadedOnce = true;

      if (reset && state.items.length === 0) state.total = page.total !== null ? page.total : 0;

      render();
    } catch (error) {
      if (reset) {
        renderError(error);
      } else {
        toast(errorMessage(error), "error");
      }
    } finally {
      state.loading = false;
      if (!loadMoreButton.hidden) setBusy(loadMoreButton, false);
      if (loadMoreButton.dataset.idleLabel) setBusy(loadMoreButton, false);
      else loadMoreButton.disabled = false;
      loadMoreButton.hidden = !hasMore();
      loadMoreButton.textContent = "Load more";
    }
  }

  for (const button of filterButtons) {
    button.addEventListener("click", () => {
      state.filter = button.dataset.filter || "all";
      render();
    });
  }

  loadMoreButton.addEventListener("click", () => loadPage());

  loadPage({ reset: true });
});
