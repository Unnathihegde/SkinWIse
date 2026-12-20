import { router } from "../router.js";
import * as auth from "../auth.js";
import { api } from "../api.js";
import {
  budgetLabel,
  clear,
  confidence,
  el,
  emptyState,
  errorMessage,
  formatDate,
  getParam,
  normalizeFindings,
  qualityWarnings,
  renderLoading,
  statusPill,
  toast,
} from "../ui.js";

function humanize(value) {
  return String(value || "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function listFrom(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload.items)) return payload.items;
  return [];
}

function joinHuman(values, emptyText = "None reported") {
  const items = (Array.isArray(values) ? values : [])
    .map((value) => humanize(value))
    .filter(Boolean);
  return items.length ? items.join(", ") : emptyText;
}

function cardError(container, error, retry) {
  clear(container);
  container.appendChild(
    el("div", { class: "card-error" },
      el("p", { text: errorMessage(error) }),
      el("button", { type: "button", class: "btn btn-secondary btn-small", text: "Try again", onClick: retry }),
    ),
  );
}

function routineSteps(routine, productsById) {
  if (!routine || !Array.isArray(routine.steps)) return [];
  return routine.steps
    .slice()
    .sort((left, right) => Number(left.step_order || 0) - Number(right.step_order || 0))
    .map((step) => {
      const product = productsById.get(String(step.product_id));
      if (product) return product.name;
      if (step.product_id !== null && step.product_id !== undefined) {
        return `Product #${step.product_id}`;
      }
      return humanize(step.category) || "Step";
    });
}

router.start(async ({ user }) => {
  const greeting = document.getElementById("greeting-name");
  const callout = document.getElementById("profile-callout");
  const profileBody = document.getElementById("profile-card-body");
  const latestBody = document.getElementById("latest-card-body");
  const routineBody = document.getElementById("routine-card-body");
  const recsBody = document.getElementById("recs-card-body");

  if (greeting) greeting.textContent = auth.displayName(user);
  if (getParam("saved") === "1") {
    toast("Your self-reported profile was saved.", "success");
  }

  renderLoading(profileBody, "Loading profile…", 2);
  renderLoading(latestBody, "Checking latest analysis…", 1);
  renderLoading(routineBody, "Loading routine…", 1);
  renderLoading(recsBody, "Checking recommendations…", 1);

  async function loadProfile() {
    try {
      const profile = await auth.fetchProfile();
      clear(profileBody);

      const hasProfile = profile && typeof profile === "object" && profile.skin_type;
      callout.hidden = Boolean(hasProfile);

      if (!hasProfile) {
        profileBody.appendChild(
          emptyState({
            title: "No self-reported profile yet",
            message: "Add your skin type, concerns, and preferences to make guidance more relevant.",
            actionLabel: "Fill in profile",
            actionHref: "onboarding.html",
          }),
        );
        return;
      }

      const rows = [
        ["Skin type", humanize(profile.skin_type)],
        ["Concerns", joinHuman(profile.concerns)],
        ["Ingredient exclusions", joinHuman(profile.ingredient_exclusions, "None listed")],
        ["Budget", budgetLabel(profile.budget_max)],
        ["Categories", joinHuman(profile.preferred_categories, "All categories")],
      ];
      const dl = el("dl", { class: "kv-list" });
      for (const [label, value] of rows) {
        dl.appendChild(el("div", { class: "kv" }, el("dt", { text: label }), el("dd", { text: value })));
      }
      profileBody.appendChild(el("span", { class: "tag tag-self", text: "Self-reported" }));
      profileBody.appendChild(dl);
    } catch (error) {
      cardError(profileBody, error, loadProfile);
    }
  }

  async function loadLatest() {
    try {
      const payload = await api.get("/analysis");
      const items = listFrom(payload);
      clear(latestBody);

      if (!items.length) {
        latestBody.appendChild(
          emptyState({
            title: "No analyses yet",
            message: "When you upload a photo, the latest result will be summarised here.",
            actionLabel: "Start an analysis",
            actionHref: "analysis.html",
          }),
        );
        return;
      }

      const analysis = items[0] || {};
      const head = el("div", { class: "latest-head" });
      head.append(statusPill(analysis.status));
      head.appendChild(el("span", { class: "muted small", text: formatDate(analysis.created_at) }));
      latestBody.appendChild(head);

      const status = String(analysis.status || "").toLowerCase();
      if (status === "model_unavailable") {
        latestBody.appendChild(
          el("p", {
            class: "card-copy",
            text: "The analysis model isn't available yet. Quality checks ran, but no skin analysis was produced.",
          }),
        );
      } else if (status === "failed") {
        latestBody.appendChild(el("p", { class: "card-copy", text: "The last analysis did not complete." }));
      } else {
        const findings = normalizeFindings(analysis);
        if (findings.length) {
          const list = el("ul", { class: "mini-list" });
          for (const finding of findings.slice(0, 3)) {
            list.appendChild(
              el("li", {},
                el("span", { text: finding.label }),
                el("span", { class: "muted small", text: confidence(finding.confidence) }),
              ),
            );
          }
          latestBody.appendChild(list);
        } else if (status === "completed") {
          latestBody.appendChild(el("p", { class: "card-copy", text: "No visible cosmetic findings were flagged in the last analysis." }));
        }
      }

      const warnings = qualityWarnings(analysis);
      if (warnings.length) {
        latestBody.appendChild(
          el("p", { class: "muted small", text: `${warnings.length} quality ${warnings.length === 1 ? "warning" : "warnings"} noted.` }),
        );
      }

      if (analysis.id !== null && analysis.id !== undefined) {
        latestBody.appendChild(
          el("a", {
            class: "link-arrow link-inline",
            href: `analysis.html?id=${encodeURIComponent(String(analysis.id))}`,
            text: "Open result",
          }),
        );
      }
    } catch (error) {
      cardError(latestBody, error, loadLatest);
    }
  }

  async function loadRoutine() {
    try {
      const [routinesPayload, productsPayload] = await Promise.all([
        api.get("/routines"),
        api.get("/products?limit=500").catch(() => []),
      ]);
      const routines = Array.isArray(routinesPayload) ? routinesPayload : [];
      const products = Array.isArray(productsPayload) ? productsPayload : [];
      const productsById = new Map(
        products.map((product) => [String(product.id), product]),
      );

      const latest = { morning: null, evening: null };
      for (const routine of routines) {
        const period = String(routine.time_of_day || "").toLowerCase();
        if ((period === "morning" || period === "evening") && !latest[period]) {
          latest[period] = routine;
        }
      }

      const morning = routineSteps(latest.morning, productsById);
      const evening = routineSteps(latest.evening, productsById);
      clear(routineBody);

      if (!morning.length && !evening.length) {
        routineBody.appendChild(
          emptyState({
            title: "No routine saved yet",
            message: "Add morning and evening steps whenever you're ready.",
            actionLabel: "Open routine builder",
            actionHref: "routine.html",
          }),
        );
        return;
      }

      const summary = el("div", { class: "routine-summary" });
      for (const [label, steps] of [["Morning", morning], ["Evening", evening]]) {
        const block = el("div", { class: "routine-summary-block" });
        block.appendChild(
          el("p", { class: "routine-summary-head", text: `${label} · ${steps.length} ${steps.length === 1 ? "step" : "steps"}` }),
        );
        if (steps.length) {
          const list = el("ol", { class: "mini-steps" });
          for (const step of steps.slice(0, 3)) {
            list.appendChild(el("li", { text: step }));
          }
          if (steps.length > 3) {
            list.appendChild(el("li", { class: "muted", text: `+ ${steps.length - 3} more` }));
          }
          block.appendChild(list);
        } else {
          block.appendChild(el("p", { class: "muted small", text: "No steps yet." }));
        }
        summary.appendChild(block);
      }
      routineBody.appendChild(summary);
    } catch (error) {
      cardError(routineBody, error, loadRoutine);
    }
  }

  async function loadRecommendations() {
    try {
      const payload = await api.get("/recommendations");
      const items = listFrom(payload);
      const catalogueEmpty = Boolean(payload && payload.catalogue_empty);
      clear(recsBody);

      if (!items.length) {
        recsBody.appendChild(
          emptyState({
            title: catalogueEmpty ? "The catalogue is empty right now" : "No products matched right now",
            message: catalogueEmpty
              ? "No products are available yet. Nothing is invented to fill the space."
              : "Complete your self-reported profile or check back once the catalogue has products that fit.",
            actionLabel: catalogueEmpty ? "View recommendations" : "Update my profile",
            actionHref: catalogueEmpty ? "recommendations.html" : "onboarding.html",
          }),
        );
        return;
      }

      recsBody.appendChild(
        el("p", { class: "stat-line" },
          el("strong", { text: String(items.length) }),
          ` ${items.length === 1 ? "product" : "products"} currently matched to your profile.`,
        ),
      );
      const list = el("ul", { class: "mini-list" });
      for (const product of items.slice(0, 2)) {
        const name = String(product.name || "Unnamed product");
        const category = product.category ? humanize(product.category) : "";
        list.appendChild(
          el("li", {},
            el("span", { text: category ? `${name} · ${category}` : name }),
          ),
        );
      }
      recsBody.appendChild(list);
      recsBody.appendChild(
        el("a", { class: "link-arrow link-inline", href: "recommendations.html", text: "See reasons for each product" }),
      );
    } catch (error) {
      cardError(recsBody, error, loadRecommendations);
    }
  }

  await Promise.allSettled([loadProfile(), loadLatest(), loadRoutine(), loadRecommendations()]);
});
