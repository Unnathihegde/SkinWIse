import { router } from "../router.js";
import * as auth from "../auth.js";
import { api } from "../api.js";
import {
  budgetLabel,
  clear,
  el,
  errorMessage,
  formatPrice,
  renderLoading,
  setBusy,
  showFormAlert,
  toast,
} from "../ui.js";

function humanize(value) {
  return String(value || "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function itemsFrom(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload.items)) return payload.items;
  return [];
}

function safeProductUrl(value) {
  if (typeof value !== "string" || !value.trim()) return "";
  try {
    const url = new URL(value, window.location.href);
    if (url.protocol === "http:" || url.protocol === "https:") return url.href;
  } catch {
    return "";
  }
  return "";
}

function priceText(product) {
  if (product.price === null || product.price === undefined) {
    return "Price not shown on the official site";
  }
  if (typeof product.price_display === "string" && product.price_display.trim()) {
    return product.price_display.trim();
  }
  return formatPrice(product.price, product.currency);
}

router.start(async () => {
  const list = document.getElementById("recommendations-list");
  const alertBox = document.getElementById("recommendations-alert");
  const noticesBox = document.getElementById("recommendations-notices");
  const concernsGroup = document.getElementById("recommendations-concerns");
  const excludeGroup = document.getElementById("recommendations-exclude");
  const brandSelect = document.getElementById("recommendations-brand");
  const categorySelect = document.getElementById("recommendations-category");
  const profileBanner = document.getElementById("recommendations-profile");
  const refreshButton = document.getElementById("recommendations-refresh");

  function selectedConcerns() {
    if (!concernsGroup) return [];
    return Array.from(concernsGroup.querySelectorAll('input[name="concern"]:checked'))
      .map((input) => input.value)
      .filter(Boolean);
  }

  function selectedExclusions() {
    if (!excludeGroup) return [];
    return Array.from(excludeGroup.querySelectorAll('input[name="exclude"]:checked'))
      .map((input) => input.value)
      .filter(Boolean);
  }

  async function populateBrandOptions() {
    if (!brandSelect) return;
    try {
      const products = await api.get("/products");
      if (!Array.isArray(products)) return;
      const brands = Array.from(
        new Set(products.map((item) => (item && item.brand ? String(item.brand).trim() : "")).filter(Boolean)),
      ).sort((a, b) => a.localeCompare(b));
      for (const brand of brands) {
        brandSelect.appendChild(el("option", { value: brand, text: brand }));
      }
    } catch {
      // Keep default "All brands" option if catalogue list fails.
    }
  }

  function renderProfile(profile) {
    clear(profileBanner);
    if (!profile || typeof profile !== "object" || !profile.skin_type) {
      profileBanner.hidden = true;
      return;
    }
    profileBanner.hidden = false;
    profileBanner.appendChild(el("span", { class: "tag tag-self", text: "Self-reported profile" }));
    const grid = el("div", { class: "profile-banner-grid" });
    const facts = [
      ["Skin type", humanize(profile.skin_type)],
      ["Budget", budgetLabel(profile.budget_max)],
      ["Concerns", (profile.concerns || []).map(humanize).join(", ") || "None listed"],
      ["Categories", (profile.preferred_categories || []).map(humanize).join(", ") || "All categories"],
      ["Avoiding", (profile.ingredient_exclusions || []).map(humanize).join(", ") || "Nothing listed"],
    ];
    for (const [label, value] of facts) {
      grid.appendChild(el("div", { class: "profile-fact" }, el("span", { class: "profile-fact-label", text: label }), el("span", { class: "profile-fact-value", text: value })));
    }
    profileBanner.appendChild(grid);
  }

  function productCard(product) {
    const card = el("article", { class: "product-card" });
    const top = el("div", { class: "product-top" });
    if (product.category) {
      top.appendChild(el("span", { class: "tag", text: humanize(product.category) }));
    }
    const price = priceText(product);
    if (price) top.appendChild(el("span", { class: "product-price", text: price }));
    card.appendChild(top);

    if (product.price !== null && product.price !== undefined && product.price_checked_at) {
      card.appendChild(
        el("p", {
          class: "muted small",
          text: `price checked on ${String(product.price_checked_at)}`,
        }),
      );
    }

    if (product.brand) {
      card.appendChild(el("p", { class: "product-brand", text: String(product.brand) }));
    }
    card.appendChild(el("h2", { class: "product-name", text: String(product.name || "Unnamed product") }));

    if (Array.isArray(product.concern_tags) && product.concern_tags.length) {
      const tagRow = el("div", { class: "chip-group" });
      for (const tag of product.concern_tags) {
        if (!tag) continue;
        tagRow.appendChild(el("span", { class: "tag", text: String(tag) }));
      }
      if (tagRow.childNodes.length) card.appendChild(tagRow);
    }

    const reason = typeof product.reason === "string" && product.reason.trim()
      ? product.reason.trim()
      : "No reason was provided for this product.";
    const reasonBlock = el("div", { class: "reason-block" },
      el("p", { class: "reason-label", text: "Why this product" }),
      el("p", { class: "reason-text", text: reason }),
    );
    card.appendChild(reasonBlock);

    const url = safeProductUrl(product.url || product.source_url || product.product_url);
    if (url) {
      card.appendChild(
        el("a", {
          class: "link-arrow link-inline",
          href: url,
          target: "_blank",
          rel: "noopener noreferrer",
          text: "Buy on official site",
        }),
      );
    }
    return card;
  }

  function renderEmpty(payload) {
    clear(list);
    const catalogueEmpty = payload && payload.catalogue_empty === true;
    const wrap = el("div", { class: "empty-state" },
      el("div", { class: "empty-mark", "aria-hidden": "true" }, el("span")),
      el("h2", { class: "empty-title", text: catalogueEmpty ? "The product catalogue is empty" : "No products matched right now" }),
      el("p", {
        class: "empty-message",
        text: catalogueEmpty
          ? "No products are available yet. SkinWise does not invent products, prices, or links — recommendations will appear here once the catalogue is ready."
          : "No product matched yet. This usually means you haven't filled in your self-reported profile, or nothing in the catalogue fits your current preferences. You can update your profile and try again.",
      }),
    );
    const actions = el("div", { class: "empty-actions" });
    actions.appendChild(el("a", { class: "btn btn-primary", href: "onboarding.html", text: "Update my profile" }));
    actions.appendChild(el("a", { class: "btn btn-secondary", href: "analysis.html", text: "Run an analysis" }));
    wrap.appendChild(actions);
    list.appendChild(wrap);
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
          onClick: () => loadRecommendations(),
        }),
      ),
    );
  }

  async function loadRecommendations({ refresh = false } = {}) {
    clear(alertBox);
    if (noticesBox) clear(noticesBox);
    if (refresh) setBusy(refreshButton, true, "Refreshing…");
    renderLoading(list, "Finding products that fit your profile…", 3);

    try {
      const params = new URLSearchParams();
      for (const concern of selectedConcerns()) {
        params.append("concerns", concern);
      }
      for (const excl of selectedExclusions()) {
        params.append("exclude", excl);
      }
      if (brandSelect && brandSelect.value) {
        params.set("brand", brandSelect.value);
      }
      if (categorySelect && categorySelect.value) {
        params.set("category", categorySelect.value);
      }
      const query = params.toString();
      const payload = await api.get(query ? `/recommendations?${query}` : "/recommendations");
      if (noticesBox && payload && Array.isArray(payload.missing_concern_notices) && payload.missing_concern_notices.length) {
        showFormAlert(noticesBox, payload.missing_concern_notices.join(" "), "info");
      }
      const items = itemsFrom(payload);
      if (!items.length) {
        renderEmpty(payload);
        return;
      }
      clear(list);
      list.appendChild(
        el("p", {
          class: "muted small recommendations-count",
          text: `${items.length} ${items.length === 1 ? "product" : "products"} shown. Each includes the reason it was matched.`,
        }),
      );
      const grid = el("div", { class: "product-grid" });
      for (const product of items) {
        if (!product || typeof product !== "object") continue;
        grid.appendChild(productCard(product));
      }
      list.appendChild(grid);
      if (refresh) toast("Recommendations refreshed.", "success");
    } catch (error) {
      renderError(error);
    } finally {
      if (refresh) setBusy(refreshButton, false);
    }
  }

  refreshButton.addEventListener("click", () => loadRecommendations({ refresh: true }));
  if (concernsGroup) {
    concernsGroup.addEventListener("change", () => loadRecommendations());
  }
  if (excludeGroup) {
    excludeGroup.addEventListener("change", () => loadRecommendations());
  }
  if (brandSelect) {
    brandSelect.addEventListener("change", () => loadRecommendations());
  }
  if (categorySelect) {
    categorySelect.addEventListener("change", () => loadRecommendations());
  }

  // Profile is supplementary context; a failure here does not hide recommendations.
  const profilePromise = auth.fetchProfile().catch(() => {
    showFormAlert(alertBox, "We couldn't load your self-reported profile, so these suggestions may not reflect it.", "error");
    return null;
  });

  await Promise.all([populateBrandOptions(), loadRecommendations(), profilePromise.then(renderProfile)]);
});
