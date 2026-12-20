/**
 * Page bootstrap and guards for the multi-page SkinWise frontend.
 * Each page module calls router.start(handler) once.
 */

import { PAGE_ROUTES } from "./config.js";
import * as auth from "./auth.js";
import {
  errorMessage,
  mountShell,
  renderFatal,
  revealAfterLoad,
} from "./ui.js";

export function currentPage() {
  return document.body.dataset.page || "landing";
}

export function navigate(path, { replace = false } = {}) {
  if (replace) window.location.replace(path);
  else window.location.assign(path);
}

function onLogout() {
  return auth.logout().then(() => {
    navigate("index.html?loggedout=1", { replace: true });
  });
}

export async function start(handler) {
  const page = currentPage();
  const route = PAGE_ROUTES[page] || PAGE_ROUTES.landing;
  document.title = route.title;
  revealAfterLoad();

  let user = null;

  if (route.auth) {
    try {
      user = await auth.requireUser();
    } catch (error) {
      mountShell({ page, user: null, onLogout });
      renderFatal(errorMessage(error), { onRetry: () => window.location.reload() });
      return;
    }
    if (!user) return;
  } else {
    // Best-effort session probe for public and guest-only pages. An anonymous
    // visitor gets a normal 401 from /auth/me (and /auth/refresh), which is
    // handled quietly here; a signed-in visitor sees their session immediately
    // even when the API is on a different host and the CSRF cookie is not
    // readable by this origin.
    try {
      user = await auth.loadUser({ redirectOn401: false, force: true });
    } catch {
      user = null;
    }
    if (route.guestOnly && user) {
      navigate("dashboard.html", { replace: true });
      return;
    }
  }

  mountShell({ page, user, onLogout });

  try {
    await handler({ user, page });
  } catch (error) {
    renderFatal(errorMessage(error), { onRetry: () => window.location.reload() });
  }
}

export const router = { start, navigate, currentPage };
export default router;
