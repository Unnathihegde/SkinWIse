/**
 * Shared UI primitives. All API-provided strings are inserted with
 * textContent / DOM text nodes — never innerHTML.
 */

import { APP_NAME } from "./config.js";
import { displayName as userDisplayName, initials as userInitials } from "./auth.js";
import { describeError } from "./api.js";

export function qs(selector, root = document) {
  return root.querySelector(selector);
}

export function qsa(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

function appendChildren(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) {
      appendChildren(node, child);
    } else if (child instanceof Node) {
      node.appendChild(child);
    } else {
      node.appendChild(document.createTextNode(String(child)));
    }
  }
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = String(value);
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key === "style") Object.assign(node.style, value);
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (["disabled", "checked", "required", "selected", "hidden", "readOnly"].includes(key)) {
      node[key] = Boolean(value);
    } else if (value === true) {
      node.setAttribute(key, "");
    } else {
      node.setAttribute(key, String(value));
    }
  }
  appendChildren(node, children);
  return node;
}

export function clear(node) {
  if (node) node.replaceChildren();
  return node;
}

export function spinner(label = "Loading") {
  return el(
    "span",
    { class: "loading-inline", role: "status", "aria-label": label },
    el("span", { class: "spinner", "aria-hidden": "true" }),
  );
}

export function renderLoading(container, label = "Loading…", rows = 2) {
  if (!container) return;
  clear(container);
  const wrap = el("div", { class: "loading-block", "aria-busy": "true" });
  wrap.appendChild(
    el("p", { class: "loading-caption" }, el("span", { class: "spinner", "aria-hidden": "true" }), label),
  );
  for (let index = 0; index < rows; index += 1) {
    wrap.appendChild(el("div", { class: "skeleton", style: { width: `${88 - index * 14}%` } }));
  }
  container.appendChild(wrap);
}

export function setBusy(button, busy, busyLabel = "Working…") {
  if (!button) return;
  if (busy) {
    if (!button.dataset.idleLabel) button.dataset.idleLabel = button.textContent;
    button.disabled = true;
    button.classList.add("is-busy");
    button.setAttribute("aria-busy", "true");
    button.replaceChildren(
      el("span", { class: "spinner spinner-on-button", "aria-hidden": "true" }),
      el("span", { text: busyLabel }),
    );
  } else {
    button.disabled = false;
    button.classList.remove("is-busy");
    button.removeAttribute("aria-busy");
    if (button.dataset.idleLabel) {
      button.textContent = button.dataset.idleLabel;
      delete button.dataset.idleLabel;
    }
  }
}

export function showFormAlert(container, message, type = "error") {
  if (!container) return null;
  clear(container);
  const alert = el("div", {
    class: type === "error" ? "alert alert-error" : "alert alert-success",
    role: type === "error" ? "alert" : "status",
    text: message,
  });
  container.appendChild(alert);
  return alert;
}

export function clearFormAlert(container) {
  clear(container);
}

export function setFieldError(input, message) {
  if (!input) return;
  const errorNode = document.getElementById(`${input.id}-error`);
  if (message) {
    input.setAttribute("aria-invalid", "true");
    input.classList.add("is-invalid");
    if (errorNode) errorNode.textContent = message;
  } else {
    input.removeAttribute("aria-invalid");
    input.classList.remove("is-invalid");
    if (errorNode) errorNode.textContent = "";
  }
}

export function clearFormErrors(form) {
  qsa("[aria-invalid]", form).forEach((node) => {
    node.removeAttribute("aria-invalid");
    node.classList.remove("is-invalid");
  });
  qsa(".field-error", form).forEach((node) => {
    node.textContent = "";
  });
}

export function bindErrorClear(input) {
  if (!input) return;
  const clearOne = () => setFieldError(input, "");
  input.addEventListener("input", clearOne);
  input.addEventListener("change", clearOne);
}

export function isValidEmail(value) {
  const email = String(value || "").trim();
  if (email.length < 6 || email.length > 254) return false;
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email);
}

export function passwordProblem(value, minimum = 10) {
  const password = String(value || "");
  if (password.length < minimum) return `Use at least ${minimum} characters.`;
  return "";
}

export function initPasswordToggle(button, input) {
  if (!button || !input) return;
  const label = button.querySelector(".toggle-label");
  button.addEventListener("click", () => {
    const showing = input.type === "text";
    input.type = showing ? "password" : "text";
    button.setAttribute("aria-pressed", String(!showing));
    button.setAttribute("aria-label", showing ? "Show password" : "Hide password");
    if (label) label.textContent = showing ? "Show" : "Hide";
  });
}

export function getParam(name) {
  return new URLSearchParams(window.location.search).get(name);
}

export function safeRedirect(target, fallback = "dashboard.html") {
  if (!target) return fallback;
  const allowed = new Set([
    "dashboard.html",
    "analysis.html",
    "history.html",
    "recommendations.html",
    "routine.html",
    "settings.html",
    "onboarding.html",
  ]);
  try {
    const url = new URL(target, window.location.href);
    if (url.origin !== window.location.origin) return fallback;
    const file = url.pathname.split("/").pop();
    if (!allowed.has(file)) return fallback;
    return `${file}${url.search}`;
  } catch {
    return fallback;
  }
}

export function formatDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatPrice(amount, currency) {
  if (amount === null || amount === undefined || amount === "") return "";
  const numeric = typeof amount === "number" ? amount : Number(amount);
  if (!Number.isFinite(numeric)) return "";
  const code = typeof currency === "string" && /^[A-Za-z]{3}$/.test(currency) ? currency.toUpperCase() : "USD";
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency: code }).format(numeric);
  } catch {
    return `${code} ${numeric.toFixed(2)}`;
  }
}

export function budgetLabel(value) {
  if (value === null || value === undefined || value === "") return "No limit";
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) return "No limit";
  return `Up to ${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(numeric)} per product`;
}

export function statusInfo(status) {
  const key = String(status || "").toLowerCase();
  if (key === "completed" || key === "complete" || key === "done") {
    return { label: "Analysis complete", tone: "sage" };
  }
  if (key === "model_unavailable") return { label: "Model unavailable", tone: "blush" };
  if (key === "processing" || key === "pending" || key === "queued") {
    return { label: "In progress", tone: "sand" };
  }
  if (key === "failed" || key === "error") return { label: "Analysis failed", tone: "red" };
  return { label: "Status unknown", tone: "sand" };
}

export function statusPill(status) {
  const info = statusInfo(status);
  return el("span", { class: `pill pill-${info.tone}`, text: info.label });
}

export function confidencePercent(value) {
  if (value === null || value === undefined || value === "") return null;
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return null;
  const percent = numeric <= 1 ? numeric * 100 : numeric;
  return Math.max(0, Math.min(100, Math.round(percent)));
}

export function confidence(value) {
  const percent = confidencePercent(value);
  if (percent === null) return "Confidence not reported";
  return `${percent}% confidence`;
}

export function toast(message, type = "success", timeout = 4200) {
  let region = document.getElementById("toast-region");
  if (!region) {
    region = el("div", { id: "toast-region", class: "toast-region", "aria-live": "polite" });
    document.body.appendChild(region);
  }
  const node = el(
    "div",
    { class: `toast toast-${type}`, role: type === "error" ? "alert" : "status" },
    el("span", { class: "toast-text", text: message }),
    el(
      "button",
      {
        type: "button",
        class: "toast-close",
        "aria-label": "Dismiss notification",
        onClick: () => node.remove(),
      },
      "×",
    ),
  );
  region.appendChild(node);
  if (timeout > 0) {
    window.setTimeout(() => {
      if (node.isConnected) node.remove();
    }, timeout);
  }
  return node;
}

export function confirmDialog({
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false,
}) {
  return new Promise((resolve) => {
    if (typeof HTMLDialogElement === "undefined") {
      resolve(window.confirm(`${title}\n\n${message}`));
      return;
    }
    const dialog = el("dialog", { class: "dialog" });
    const cancelButton = el("button", {
      type: "button",
      class: "btn btn-secondary",
      text: cancelLabel,
      autofocus: true,
    });
    const confirmButton = el("button", {
      type: "button",
      class: `btn ${danger ? "btn-danger" : "btn-primary"}`,
      text: confirmLabel,
    });

    cancelButton.addEventListener("click", () => dialog.close("cancel"));
    confirmButton.addEventListener("click", () => dialog.close("confirm"));
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close("cancel");
    });
    dialog.addEventListener("close", () => {
      const confirmed = dialog.returnValue === "confirm";
      dialog.remove();
      resolve(confirmed);
    });

    dialog.append(
      el("div", { class: "dialog-panel" },
        el("h2", { class: "dialog-title", text: title }),
        el("p", { class: "dialog-message", text: message }),
        el("div", { class: "dialog-actions" }, cancelButton, confirmButton),
      ),
    );
    document.body.appendChild(dialog);
    dialog.showModal();
  });
}

export function emptyState({ title, message, actionLabel, actionHref, onAction }) {
  const card = el("div", { class: "empty-state" },
    el("div", { class: "empty-mark", "aria-hidden": "true" }, el("span")),
    el("h3", { class: "empty-title", text: title }),
  );
  if (message) card.appendChild(el("p", { class: "empty-message", text: message }));
  if (actionLabel) {
    if (actionHref) {
      card.appendChild(el("a", { class: "btn btn-primary", href: actionHref, text: actionLabel }));
    } else if (typeof onAction === "function") {
      card.appendChild(el("button", { type: "button", class: "btn btn-primary", text: actionLabel, onClick: onAction }));
    }
  }
  return card;
}

export function renderFatal(message, { onRetry = null } = {}) {
  const main = qs("#main");
  if (!main) return;
  clear(main);
  const card = el("section", { class: "section shell" },
    el("div", { class: "state-card state-error" },
      el("p", { class: "eyebrow", text: "Connection problem" }),
      el("h1", { class: "state-title", text: "We couldn't load this page" }),
      el("p", { class: "state-message", text: message || "Please try again in a moment." }),
    ),
  );
  if (onRetry) {
    card.firstChild.appendChild(
      el("button", { type: "button", class: "btn btn-primary", text: "Try again", onClick: () => onRetry() }),
    );
  }
  main.appendChild(card);
}

export function errorMessage(error) {
  return describeError(error);
}

function brandMark() {
  return el("span", { class: "brand-mark", "aria-hidden": "true" }, el("span", { class: "brand-mark-core" }));
}

function buildHeader({ page, user, onLogout }) {
  const header = el("header", { class: "site-header" });
  const inner = el("div", { class: "shell header-inner" });

  const brand = el("a", { class: "brand", href: "index.html", "aria-label": `${APP_NAME} home` });
  brand.append(brandMark(), el("span", { class: "brand-name", text: APP_NAME }));

  const toggle = el(
    "button",
    {
      type: "button",
      class: "nav-toggle",
      "aria-expanded": "false",
      "aria-controls": "primary-nav",
      "aria-label": "Open navigation",
    },
    el("span", { class: "nav-toggle-bar", "aria-hidden": "true" }),
    el("span", { class: "nav-toggle-bar", "aria-hidden": "true" }),
    el("span", { class: "nav-toggle-bar", "aria-hidden": "true" }),
  );

  const nav = el("nav", { id: "primary-nav", class: "primary-nav", "aria-label": "Primary" });
  const links = el("div", { class: "nav-links" });

  if (user) {
    const items = [
      ["dashboard", "dashboard.html", "Dashboard"],
      ["analysis", "analysis.html", "Analyze"],
      ["history", "history.html", "History"],
      ["recommendations", "recommendations.html", "Recommendations"],
      ["routine", "routine.html", "Routine"],
    ];
    for (const [key, href, label] of items) {
      links.appendChild(
        el("a", {
          class: `nav-link${page === key ? " is-active" : ""}`,
          href,
          text: label,
          "aria-current": page === key ? "page" : null,
        }),
      );
    }
  } else {
    links.appendChild(el("a", { class: "nav-link", href: "index.html#how", text: "How it works" }));
    links.appendChild(el("a", { class: "nav-link", href: "index.html#privacy", text: "Privacy & safety" }));
    links.appendChild(el("a", { class: "nav-link", href: "index.html#features", text: "Features" }));
  }

  const actions = el("div", { class: "nav-actions" });
  if (user) {
    actions.appendChild(
      el("a", {
        class: `nav-link nav-link-quiet${page === "settings" ? " is-active" : ""}`,
        href: "settings.html",
        text: "Settings",
        "aria-current": page === "settings" ? "page" : null,
      }),
    );
    const chip = el("span", { class: "user-chip" },
      el("span", { class: "avatar", "aria-hidden": "true", text: userInitials(user) }),
      el("span", { class: "user-chip-name", text: userDisplayName(user) }),
    );
    const signOut = el("button", {
      type: "button",
      class: "btn btn-secondary btn-small",
      text: "Sign out",
      onClick: async () => {
        if (!onLogout) return;
        setBusy(signOut, true, "Signing out…");
        try {
          await onLogout();
        } catch (error) {
          setBusy(signOut, false);
          toast(errorMessage(error), "error");
        }
      },
    });
    actions.append(chip, signOut);
  } else {
    actions.appendChild(el("a", { class: "nav-link nav-link-quiet", href: "login.html", text: "Sign in" }));
    actions.appendChild(el("a", { class: "btn btn-primary btn-small", href: "register.html", text: "Create account" }));
  }

  nav.append(links, actions);
  inner.append(brand, toggle, nav);
  header.appendChild(inner);

  const closeNav = () => {
    nav.classList.remove("is-open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Open navigation");
  };
  toggle.addEventListener("click", () => {
    const open = !nav.classList.contains("is-open");
    nav.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
  });
  nav.addEventListener("click", (event) => {
    if (event.target.closest("a, button")) closeNav();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeNav();
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 900) closeNav();
  });

  return header;
}

function buildFooter() {
  const footer = el("footer", { class: "site-footer" });
  const shell = el("div", { class: "shell" });
  const top = el("div", { class: "footer-top" });

  const brand = el("div", { class: "footer-brand" });
  const brandRow = el("a", { class: "brand brand-footer", href: "index.html" });
  brandRow.append(brandMark(), el("span", { class: "brand-name", text: APP_NAME }));
  brand.append(
    brandRow,
    el("p", {
      class: "footer-blurb",
      text: "Considered skincare guidance from a photo and your own self-reported profile. Cosmetic information only — not a medical diagnosis.",
    }),
  );

  const columns = el("div", { class: "footer-columns" });
  const groups = [
    ["Explore", [
      ["index.html#how", "How it works"],
      ["index.html#features", "Features"],
      ["index.html#privacy", "Privacy & safety"],
      ["analysis.html", "New analysis"],
    ]],
    ["Your space", [
      ["dashboard.html", "Dashboard"],
      ["history.html", "History"],
      ["recommendations.html", "Recommendations"],
      ["routine.html", "Routine builder"],
      ["settings.html", "Settings"],
    ]],
    ["Account", [
      ["login.html", "Sign in"],
      ["register.html", "Create account"],
    ]],
  ];
  for (const [heading, links] of groups) {
    const group = el("div", { class: "footer-group" }, el("h2", { class: "footer-heading", text: heading }));
    const list = el("ul", { class: "footer-list" });
    for (const [href, label] of links) {
      list.appendChild(el("li", {}, el("a", { href, text: label })));
    }
    group.appendChild(list);
    columns.appendChild(group);
  }

  top.append(brand, columns);
  const bottom = el("div", { class: "footer-bottom" });
  bottom.append(
    el("p", { text: `© ${new Date().getFullYear()} ${APP_NAME}. All rights reserved.` }),
    el("p", { text: "Not a medical device. Does not replace a dermatologist." }),
  );
  shell.append(top, bottom);
  footer.appendChild(shell);
  return footer;
}

export function mountShell({ page = "", user = null, onLogout = null } = {}) {
  const headerHost = document.getElementById("site-header");
  if (headerHost) {
    clear(headerHost);
    headerHost.appendChild(buildHeader({ page, user, onLogout }));
  }
  const footerHost = document.getElementById("app-footer");
  if (footerHost) {
    clear(footerHost);
    footerHost.appendChild(buildFooter());
  }
}

export function revealAfterLoad() {
  document.body.classList.remove("is-loading");
  document.body.classList.add("is-ready");
}

export function appendList(container, items, renderItem) {
  clear(container);
  for (const item of items) {
    container.appendChild(renderItem(item));
  }
}

export function keyValue(label, value) {
  return el("div", { class: "kv" },
    el("dt", { text: label }),
    el("dd", { text: value || "Not set" }),
  );
}

export function normalizeArray(value) {
  return Array.isArray(value) ? value : [];
}

export function qualityWarnings(analysis) {
  if (!analysis || typeof analysis !== "object") return [];
  const raw = analysis.quality_warnings ?? analysis.quality?.warnings ?? [];
  const list = Array.isArray(raw) ? raw : [raw];
  return list
    .map((item) => {
      if (typeof item === "string") return item.trim();
      if (item && typeof item === "object") {
        const text = item.message || item.detail || item.msg || item.code || "";
        return String(text).trim();
      }
      return item === null || item === undefined ? "" : String(item).trim();
    })
    .filter(Boolean);
}

export function normalizeFindings(analysis) {
  if (!analysis || typeof analysis !== "object") return [];
  const raw = analysis.findings ?? analysis.results ?? [];
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item) => item && typeof item === "object")
    .map((item) => ({
      label: String(item.label || item.name || item.concern || "Finding"),
      confidence: item.confidence ?? item.score ?? null,
      region: item.region || item.area || "",
    }));
}

export const DETECTOR_NAMES = ["acne", "dark_circle"];

export function normalizeDetections(analysis) {
  const empty = {
    status: "unavailable",
    model_version: null,
    detectors: {
      acne: { status: "unavailable" },
      dark_circle: { status: "unavailable" },
    },
    boxes: [],
    counts: { acne: 0, dark_circle: 0 },
    acne_count: 0,
    dark_circle_count: 0,
    message: "Detection models are not available. No boxes were drawn.",
  };
  const raw = analysis && typeof analysis === "object" ? analysis.detections : null;
  if (!raw || typeof raw !== "object") return empty;

  const detectors = {};
  for (const name of DETECTOR_NAMES) {
    const entry = raw.detectors && typeof raw.detectors === "object" ? raw.detectors[name] : null;
    const status = String(
      entry && typeof entry === "object" ? entry.status : entry,
    ).toLowerCase();
    detectors[name] = { status: status === "available" ? "available" : "unavailable" };
  }

  const boxes = [];
  const rawBoxes = Array.isArray(raw.boxes) ? raw.boxes : [];
  for (const item of rawBoxes) {
    if (!item || typeof item !== "object") continue;
    const label = String(item.label || "").toLowerCase();
    if (!DETECTOR_NAMES.includes(label)) continue;
    if (detectors[label].status !== "available") continue;
    const confidence = Number(item.confidence);
    const x = Number(item.x);
    const y = Number(item.y);
    const w = Number(item.w);
    const h = Number(item.h);
    if (![confidence, x, y, w, h].every(Number.isFinite)) continue;
    if (x < 0 || y < 0 || w <= 0 || h <= 0) continue;
    if (x + w > 1.0001 || y + h > 1.0001) continue;
    boxes.push({
      label,
      confidence: Math.max(0, Math.min(1, confidence)),
      x,
      y,
      w,
      h,
    });
  }
  boxes.sort((a, b) => b.confidence - a.confidence || a.label.localeCompare(b.label));

  const counts = { acne: 0, dark_circle: 0 };
  for (const box of boxes) counts[box.label] += 1;

  const available = DETECTOR_NAMES.filter((name) => detectors[name].status === "available");
  let status = "unavailable";
  if (available.length === DETECTOR_NAMES.length) status = "available";
  else if (available.length === 1) status = "partial";

  const message =
    typeof raw.message === "string" && raw.message.trim()
      ? raw.message.trim()
      : status === "unavailable"
        ? empty.message
        : status === "partial"
          ? "Some detection models are unavailable. Only available detector results are shown."
          : null;

  return {
    status,
    model_version:
      typeof raw.model_version === "string" && raw.model_version.trim()
        ? raw.model_version.trim()
        : null,
    detectors,
    boxes,
    counts,
    acne_count: counts.acne,
    dark_circle_count: counts.dark_circle,
    message,
  };
}

export function listItems(container, items, emptyText = "None reported") {
  clear(container);
  if (!items || !items.length) {
    container.appendChild(el("li", { class: "plain-item muted", text: emptyText }));
    return;
  }
  for (const item of items) {
    container.appendChild(el("li", { class: "plain-item", text: String(item) }));
  }
}
