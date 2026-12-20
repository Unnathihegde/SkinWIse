import { router } from "../router.js";
import * as auth from "../auth.js";
import { api } from "../api.js";
import {
  budgetLabel,
  clear,
  clearFormAlert,
  confirmDialog,
  el,
  errorMessage,
  formatDate,
  renderLoading,
  setBusy,
  showFormAlert,
  toast,
} from "../ui.js";

const DELETE_PHRASE = "DELETE MY ACCOUNT";

function humanize(value) {
  return String(value || "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function joinHuman(values, emptyText = "None reported") {
  const items = (Array.isArray(values) ? values : [])
    .map((value) => humanize(value))
    .filter(Boolean);
  return items.length ? items.join(", ") : emptyText;
}

router.start(async ({ user }) => {
  const currentUser = user || {};

  const accountEmail = document.getElementById("account-email");
  const accountCreated = document.getElementById("account-created");
  if (accountEmail) {
    accountEmail.textContent =
      typeof currentUser.email === "string" && currentUser.email
        ? currentUser.email
        : "Not available";
  }
  if (accountCreated) {
    accountCreated.textContent = currentUser.created_at
      ? formatDate(currentUser.created_at)
      : "Not available";
  }

  const summary = document.getElementById("skin-profile-summary");
  const imagesAlert = document.getElementById("images-alert");
  const deleteImagesButton = document.getElementById("delete-images");

  const sessionAlert = document.getElementById("session-alert");
  const logoutButton = document.getElementById("logout-button");

  const deleteAlert = document.getElementById("delete-account-alert");
  const deleteConfirm = document.getElementById("delete-confirm");
  const deleteAccountButton = document.getElementById("delete-account");

  async function loadProfileSummary() {
    renderLoading(summary, "Loading your self-reported profile…", 2);
    try {
      const profile = await auth.fetchProfile();
      clear(summary);

      if (!profile || typeof profile !== "object" || !profile.skin_type) {
        summary.appendChild(
          el("div", { class: "summary-empty" },
            el("p", { text: "No self-reported profile has been saved yet." }),
            el("a", { class: "btn btn-secondary btn-small", href: "onboarding.html", text: "Fill in profile" }),
          ),
        );
        return;
      }

      summary.appendChild(el("span", { class: "tag tag-self", text: "Self-reported" }));
      const dl = el("dl", { class: "kv-list" });
      const rows = [
        ["Skin type", humanize(profile.skin_type)],
        ["Concerns", joinHuman(profile.concerns)],
        ["Ingredient exclusions", joinHuman(profile.ingredient_exclusions, "None listed")],
        ["Budget", budgetLabel(profile.budget_max)],
        ["Categories", joinHuman(profile.preferred_categories, "All categories")],
      ];
      for (const [label, value] of rows) {
        dl.appendChild(el("div", { class: "kv" }, el("dt", { text: label }), el("dd", { text: value })));
      }
      summary.appendChild(dl);
    } catch (error) {
      clear(summary);
      summary.appendChild(
        el("div", { class: "summary-error" },
          el("p", { text: errorMessage(error) }),
          el("button", {
            type: "button",
            class: "btn btn-secondary btn-small",
            text: "Try again",
            onClick: () => loadProfileSummary(),
          }),
        ),
      );
    }
  }

  let deletingImages = false;

  async function fetchAllAnalyses() {
    const payload = await api.get("/analysis");
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.items)) return payload.items;
    return [];
  }

  deleteImagesButton.addEventListener("click", async () => {
    if (deletingImages) return;
    deletingImages = true;
    clearFormAlert(imagesAlert);
    setBusy(deleteImagesButton, true, "Checking stored images…");

    try {
      const analyses = (await fetchAllAnalyses()).filter(
        (analysis) => analysis && analysis.id !== null && analysis.id !== undefined,
      );

      setBusy(deleteImagesButton, false);

      if (!analyses.length) {
        showFormAlert(imagesAlert, "There are no stored images or analyses to delete.", "success");
        deletingImages = false;
        return;
      }

      const count = analyses.length;
      const confirmed = await confirmDialog({
        title: "Delete all images and analyses?",
        message: `This permanently removes ${count} stored ${count === 1 ? "analysis" : "analyses"} and ${count === 1 ? "its photo" : "their photos"} from your account. Your profile and routine stay intact. It cannot be undone.`,
        confirmLabel: count === 1 ? "Delete image" : `Delete all ${count}`,
        danger: true,
      });

      if (!confirmed) {
        deletingImages = false;
        return;
      }

      setBusy(deleteImagesButton, true, "Deleting images…");

      let deleted = 0;
      const failures = [];
      for (const analysis of analyses) {
        try {
          await api.delete(`/analysis/${encodeURIComponent(String(analysis.id))}`);
          deleted += 1;
        } catch (error) {
          failures.push(errorMessage(error));
        }
      }

      if (!failures.length) {
        showFormAlert(
          imagesAlert,
          `Deleted ${deleted} stored ${deleted === 1 ? "image and analysis" : "images and analyses"}.`,
          "success",
        );
        toast("Stored images deleted.", "success");
      } else {
        const remaining = count - deleted;
        showFormAlert(
          imagesAlert,
          `Deleted ${deleted} of ${count} stored ${count === 1 ? "image and analysis" : "images and analyses"}. ${remaining} could not be deleted: ${failures[0]}`,
          "error",
        );
      }
    } catch (error) {
      showFormAlert(imagesAlert, errorMessage(error), "error");
    } finally {
      deletingImages = false;
      setBusy(deleteImagesButton, false);
    }
  });

  let loggingOut = false;

  logoutButton.addEventListener("click", async () => {
    if (loggingOut) return;
    loggingOut = true;
    clearFormAlert(sessionAlert);
    setBusy(logoutButton, true, "Signing out…");
    try {
      await auth.logout();
      router.navigate("index.html?loggedout=1", { replace: true });
    } catch (error) {
      showFormAlert(sessionAlert, errorMessage(error), "error");
      setBusy(logoutButton, false);
      loggingOut = false;
    }
  });

  let deletingAccount = false;

  function syncDeleteButton() {
    deleteAccountButton.disabled = deletingAccount || deleteConfirm.value !== DELETE_PHRASE;
  }

  deleteConfirm.addEventListener("input", () => {
    clearFormAlert(deleteAlert);
    syncDeleteButton();
  });
  syncDeleteButton();

  deleteAccountButton.addEventListener("click", async () => {
    if (deletingAccount) return;
    if (deleteConfirm.value !== DELETE_PHRASE) {
      showFormAlert(deleteAlert, `Type ${DELETE_PHRASE} exactly to confirm.`, "error");
      return;
    }
    clearFormAlert(deleteAlert);
    deletingAccount = true;
    deleteConfirm.disabled = true;
    setBusy(deleteAccountButton, true, "Deleting account…");

    try {
      await api.delete("/users/me");
      auth.clearCachedUser();
      router.navigate("index.html?deleted=1", { replace: true });
    } catch (error) {
      deletingAccount = false;
      deleteConfirm.disabled = false;
      setBusy(deleteAccountButton, false);
      syncDeleteButton();
      showFormAlert(deleteAlert, errorMessage(error), "error");
    }
  });

  await loadProfileSummary();
});
