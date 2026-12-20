/**
 * Session helpers. Tokens live in HttpOnly cookies set by the API; this module
 * never reads, writes, or stores credentials in localStorage/sessionStorage.
 */

import { ApiError, api, clearCsrfHint } from "./api.js";

let cachedUser = null;

export function unwrapUser(payload) {
  if (!payload || typeof payload !== "object") return null;
  const candidate = payload.user && typeof payload.user === "object" ? payload.user : payload;
  if (!candidate || typeof candidate !== "object") return null;
  if (!candidate.id && !candidate.email) return null;
  return candidate;
}

export function getCachedUser() {
  return cachedUser;
}

export function setCachedUser(user) {
  cachedUser = user || null;
  return cachedUser;
}

export function clearCachedUser({ clearHint = true } = {}) {
  cachedUser = null;
  if (clearHint) clearCsrfHint();
}

export function displayName(user) {
  if (!user) return "there";
  if (typeof user.display_name === "string" && user.display_name.trim()) {
    return user.display_name.trim();
  }
  if (typeof user.name === "string" && user.name.trim()) return user.name.trim();
  if (typeof user.email === "string" && user.email.includes("@")) {
    return user.email.split("@")[0];
  }
  return "there";
}

export function initials(user) {
  const name = displayName(user);
  const parts = name.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

/**
 * Loads the current user. Returns null for an anonymous session.
 * Network and server failures are thrown so pages can show a real error state.
 */
export async function loadUser({ redirectOn401 = false, force = false } = {}) {
  if (cachedUser && !force) return cachedUser;
  try {
    const payload = await api.get("/auth/me", { redirectOn401 });
    cachedUser = unwrapUser(payload);
    return cachedUser;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      cachedUser = null;
      return null;
    }
    throw error;
  }
}

/**
 * Guard for protected pages. Redirects to login when the session is absent.
 */
export async function requireUser() {
  return loadUser({ redirectOn401: true, force: true });
}

export async function loginAccount(email, password) {
  const payload = await api.post(
    "/auth/login",
    { email, password },
    { redirectOn401: false },
  );
  const user = unwrapUser(payload);
  if (user) cachedUser = user;
  return user;
}

export async function registerAccount(email, password) {
  const payload = await api.post(
    "/auth/register",
    { email, password },
    { redirectOn401: false },
  );
  return unwrapUser(payload);
}

/**
 * Some APIs sign a user in on registration; others do not. Try the session
 * first, then fall back to an explicit login. Never invents a session.
 */
export async function establishSession(email, password) {
  const existing = await loadUser({ redirectOn401: false, force: true });
  if (existing) return existing;
  return loginAccount(email, password);
}

export async function logout() {
  try {
    await api.post("/auth/logout", null, { redirectOn401: false });
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
  } finally {
    cachedUser = null;
    clearCsrfHint();
  }
}

/**
 * Loads the saved self-reported skin profile from GET /profile.
 * Returns null when the profile has not been created yet (404).
 */
export async function fetchProfile() {
  let payload;
  try {
    payload = await api.get("/profile");
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
  if (!payload || typeof payload !== "object") return null;
  if ("profile" in payload) {
    return payload.profile && typeof payload.profile === "object" ? payload.profile : null;
  }
  return payload.id || payload.skin_type ? payload : null;
}

/**
 * Saves the self-reported skin profile with PUT /profile.
 */
export async function saveProfile(profile) {
  const payload = await api.put("/profile", profile);
  if (payload && typeof payload === "object") {
    return payload.profile && typeof payload.profile === "object" ? payload.profile : payload;
  }
  return null;
}
