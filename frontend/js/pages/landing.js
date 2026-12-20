import { router } from "../router.js";
import { getParam, toast } from "../ui.js";

router.start(({ user }) => {
  if (getParam("loggedout") === "1") {
    toast("You've been signed out.", "success");
  }
  if (getParam("deleted") === "1") {
    toast("Your account and stored data have been deleted.", "success");
  }

  const primary = document.getElementById("hero-primary");
  const secondary = document.getElementById("hero-secondary");

  if (user) {
    if (primary) {
      primary.textContent = "Go to your dashboard";
      primary.setAttribute("href", "dashboard.html");
    }
    if (secondary) {
      secondary.textContent = "Start a new analysis";
      secondary.setAttribute("href", "analysis.html");
    }
  }
});
