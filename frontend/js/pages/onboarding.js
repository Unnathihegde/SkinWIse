import { router } from "../router.js";
import * as auth from "../auth.js";
import {
  clearFormAlert,
  el,
  errorMessage,
  qsa,
  renderLoading,
  setBusy,
  showFormAlert,
  toast,
} from "../ui.js";

const PREDEFINED_EXCLUSIONS = [
  "fragrance",
  "alcohol",
  "essential_oils",
  "sulfates",
  "parabens",
  "silicones",
  "nuts",
  "latex",
];

const MAX_EXCLUSIONS = 20;
const MAX_BUDGET = 1_000_000;

router.start(async () => {
  const form = document.getElementById("onboarding-form");
  const loading = document.getElementById("profile-loading");
  const alertBox = document.getElementById("form-alert");
  const submit = document.getElementById("onboarding-submit");
  const budgetInput = document.getElementById("budget-max");
  const budgetError = document.getElementById("budget-error");
  const customInput = document.getElementById("custom-exclusion");
  const addCustomButton = document.getElementById("add-exclusion");
  const tagList = document.getElementById("exclusion-tags");

  const customExclusions = [];
  let routinePreference = null;

  function checkedValues(name) {
    return qsa(`input[name="${name}"]:checked`, form).map((input) => input.value);
  }

  function setGroupError(name, message) {
    const errorNode = document.getElementById(`${name}-error`);
    if (errorNode) errorNode.textContent = message || "";
    qsa(`input[name="${name}"]`, form).forEach((input) => {
      if (message) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
    });
  }

  function setBudgetError(message) {
    budgetError.textContent = message || "";
    if (message) budgetInput.setAttribute("aria-invalid", "true");
    else budgetInput.removeAttribute("aria-invalid");
  }

  ["skin_type", "concerns", "preferred_categories"].forEach((name) => {
    qsa(`input[name="${name}"]`, form).forEach((input) => {
      input.addEventListener("change", () => setGroupError(name, ""));
    });
  });
  budgetInput.addEventListener("input", () => setBudgetError(""));

  function renderTags() {
    tagList.replaceChildren();
    for (const value of customExclusions) {
      const remove = el(
        "button",
        {
          type: "button",
          class: "tag-remove",
          "aria-label": `Remove ${value}`,
          text: "×",
        },
      );
      remove.addEventListener("click", () => {
        const index = customExclusions.indexOf(value);
        if (index >= 0) customExclusions.splice(index, 1);
        renderTags();
      });
      tagList.appendChild(
        el("li", { class: "tag" },
          el("span", { text: value }),
          remove,
        ),
      );
    }
  }

  function addCustomExclusion() {
    const raw = customInput.value.trim().replace(/\s+/g, " ");
    if (!raw) return;
    const normalized = raw.toLowerCase();

    const predefined = qsa('input[name="ingredient_exclusions"]', form).find(
      (input) => input.value.toLowerCase() === normalized,
    );
    if (predefined) {
      predefined.checked = true;
      customInput.value = "";
      customInput.focus();
      return;
    }

    if (customExclusions.some((item) => item.toLowerCase() === normalized)) {
      customInput.value = "";
      customInput.focus();
      return;
    }

    const selectedPredefined = checkedValues("ingredient_exclusions").length;
    if (selectedPredefined + customExclusions.length >= MAX_EXCLUSIONS) {
      setGroupError("ingredient_exclusions", `Choose at most ${MAX_EXCLUSIONS} ingredients to avoid.`);
      customInput.value = "";
      return;
    }

    customExclusions.push(raw);
    customInput.value = "";
    renderTags();
    customInput.focus();
  }

  addCustomButton.addEventListener("click", addCustomExclusion);
  customInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      addCustomExclusion();
    }
  });

  function populate(profile) {
    if (!profile) return;

    const skinType = String(profile.skin_type || "");
    qsa('input[name="skin_type"]', form).forEach((input) => {
      input.checked = input.value === skinType;
    });

    const concerns = Array.isArray(profile.concerns) ? profile.concerns : [];
    qsa('input[name="concerns"]', form).forEach((input) => {
      input.checked = concerns.includes(input.value);
    });

    const exclusions = Array.isArray(profile.ingredient_exclusions)
      ? profile.ingredient_exclusions
      : [];
    const predefinedLower = new Set(PREDEFINED_EXCLUSIONS.map((item) => item.toLowerCase()));
    qsa('input[name="ingredient_exclusions"]', form).forEach((input) => {
      input.checked = exclusions.some((item) => String(item).toLowerCase() === input.value.toLowerCase());
    });
    customExclusions.length = 0;
    for (const item of exclusions) {
      if (typeof item !== "string" || !item.trim()) continue;
      if (predefinedLower.has(item.toLowerCase())) continue;
      if (!customExclusions.some((existing) => existing.toLowerCase() === item.toLowerCase())) {
        customExclusions.push(item.trim());
      }
    }
    renderTags();

    if (profile.budget_max !== null && profile.budget_max !== undefined) {
      budgetInput.value = String(profile.budget_max);
    } else {
      budgetInput.value = "";
    }

    const categories = Array.isArray(profile.preferred_categories)
      ? profile.preferred_categories
      : [];
    qsa('input[name="preferred_categories"]', form).forEach((input) => {
      input.checked = categories.includes(input.value);
    });

    routinePreference =
      typeof profile.routine_preference === "string" && profile.routine_preference.trim()
        ? profile.routine_preference.trim()
        : null;
  }

  // Show the form either way; load saved answers when the API has them.
  renderLoading(loading, "Loading your saved profile…", 2);
  loading.hidden = false;
  form.hidden = true;

  try {
    const profile = await auth.fetchProfile();
    populate(profile);
  } catch (error) {
    showFormAlert(
      alertBox,
      `We couldn't load your saved profile: ${errorMessage(error)} You can still fill this in and save it.`,
      "error",
    );
  } finally {
    loading.hidden = true;
    loading.replaceChildren();
    form.hidden = false;
  }

  function validate() {
    let valid = true;
    let firstInvalid = null;

    const skinType = checkedValues("skin_type");
    if (!skinType.length) {
      setGroupError("skin_type", "Choose the closest option for your skin type.");
      valid = false;
      firstInvalid = firstInvalid || form.querySelector('input[name="skin_type"]');
    } else {
      setGroupError("skin_type", "");
    }

    const rawBudget = budgetInput.value.trim();
    if (rawBudget) {
      const amount = Number(rawBudget);
      if (!Number.isFinite(amount)) {
        setBudgetError("Enter a number, or leave this blank for no limit.");
        valid = false;
        firstInvalid = firstInvalid || budgetInput;
      } else if (amount < 0) {
        setBudgetError("Enter a price of zero or more.");
        valid = false;
        firstInvalid = firstInvalid || budgetInput;
      } else if (amount > MAX_BUDGET) {
        setBudgetError(`Keep the limit at ${MAX_BUDGET.toLocaleString()} or less.`);
        valid = false;
        firstInvalid = firstInvalid || budgetInput;
      } else {
        setBudgetError("");
      }
    } else {
      setBudgetError("");
    }

    const predefinedSelected = checkedValues("ingredient_exclusions");
    if (predefinedSelected.length + customExclusions.length > MAX_EXCLUSIONS) {
      setGroupError("ingredient_exclusions", `Choose at most ${MAX_EXCLUSIONS} ingredients to avoid.`);
      valid = false;
      firstInvalid = firstInvalid || form.querySelector('input[name="ingredient_exclusions"]');
    } else {
      setGroupError("ingredient_exclusions", "");
    }

    if (firstInvalid) firstInvalid.focus();
    return valid;
  }

  let saving = false;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving) return;
    clearFormAlert(alertBox);
    if (!validate()) return;

    const predefinedSelected = checkedValues("ingredient_exclusions");
    const exclusions = [...predefinedSelected];
    for (const custom of customExclusions) {
      if (!exclusions.some((item) => item.toLowerCase() === custom.toLowerCase())) {
        exclusions.push(custom);
      }
    }

    const rawBudget = budgetInput.value.trim();
    const payload = {
      skin_type: checkedValues("skin_type")[0],
      concerns: checkedValues("concerns"),
      ingredient_exclusions: exclusions,
      preferred_categories: checkedValues("preferred_categories"),
      budget_max: rawBudget ? Number(rawBudget) : null,
      routine_preference: routinePreference,
    };

    saving = true;
    setBusy(submit, true, "Saving profile…");

    try {
      await auth.saveProfile(payload);
      toast("Your self-reported profile was saved.", "success", 2500);
      router.navigate("dashboard.html?saved=1");
    } catch (error) {
      showFormAlert(alertBox, errorMessage(error), "error");
      setBusy(submit, false);
      saving = false;
    }
  });
});
