/**
 * Single HTTP entry point for the SkinWise frontend.
 *
 * - Always sends cookies (credentials: "include").
 * - Sends X-CSRF-Token on unsafe methods. The token comes from the readable
 *   csrf_token cookie or from GET /api/v1/auth/csrf (the backend returns the
 *   token there as well, which also works when the API is on another host).
 * - Normalises FastAPI-style {"detail": ..., "code": ...} errors.
 * - On a 401 it tries POST /api/v1/auth/refresh exactly once, replays the
 *   original request, and only then redirects to the login page.
 * - On a 403 csrf_failed it re-syncs the CSRF token once and replays.
 */

import {
  API_BASE_URL,
  API_PREFIX,
  CSRF_COOKIE_NAME,
  CSRF_HEADER_NAME,
  REQUEST_TIMEOUT_MS,
  UNSAFE_METHODS,
  UPLOAD_TIMEOUT_MS,
} from "./config.js";

export class ApiError extends Error {
  constructor(message, { status = 0, code = "", payload = null, kind = "http" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.payload = payload;
    this.kind = kind;
  }
}

export function readCookie(name) {
  const target = `${name}=`;
  const parts = document.cookie ? document.cookie.split("; ") : [];
  for (const part of parts) {
    if (part.startsWith(target)) {
      try {
        return decodeURIComponent(part.slice(target.length));
      } catch {
        return part.slice(target.length);
      }
    }
  }
  return "";
}

let csrfTokenMemory = "";
let csrfPromise = null;

export function getCsrfToken() {
  return csrfTokenMemory || readCookie(CSRF_COOKIE_NAME);
}

/**
 * Clears the locally remembered CSRF token (and the readable cookie when the
 * API shares this host). Only a UI hint: the server remains the authority and
 * the next unsafe request fetches a fresh token when needed.
 */
export function clearCsrfHint() {
  csrfTokenMemory = "";
  document.cookie = `${CSRF_COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax`;
}

function isUnsafe(method) {
  return UNSAFE_METHODS.includes(String(method || "GET").toUpperCase());
}

function buildUrl(path) {
  if (/^https?:\/\//i.test(path)) return path;
  const suffix = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${API_PREFIX}${suffix}`;
}

function connectionErrorMessage() {
  const origin =
    typeof window !== "undefined" && window.location && window.location.origin
      ? window.location.origin
      : "the frontend origin";
  return (
    `Server not running or unreachable at ${API_BASE_URL}. ` +
    "Check that the backend is running (uvicorn backend.app.main:app --reload --port 8000), " +
    "that the API URL in frontend/js/config.js is correct, and that " +
    `the frontend origin (${origin}) is listed in CORS_ORIGINS in .env.`
  );
}

function formatHttpErrorMessage(status, statusText, payload, { upload = false } = {}) {
  const statusLabel = `${status}${statusText ? ` ${statusText}` : ""}`;
  const detail = extractMessage(payload, "");
  if (detail) return `Server returned ${statusLabel}: ${detail}`;
  return upload
    ? `Upload failed (${statusLabel}). Check the backend log for details.`
    : `Request failed (${statusLabel}). Check the backend log for details.`;
}

function extractMessage(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload === "string") return payload;
  if (typeof payload.detail === "string") return payload.detail;
  if (Array.isArray(payload.detail)) {
    const messages = payload.detail
      .map((item) => {
        if (!item || typeof item !== "object") return String(item || "");
        const location = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== "body" && part !== "query").join(".")
          : "";
        const text = item.msg || item.message || "";
        if (!text) return "";
        return location ? `${location}: ${text}` : text;
      })
      .filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  if (payload.detail && typeof payload.detail === "object") {
    return payload.detail.message || payload.detail.msg || fallback;
  }
  if (typeof payload.message === "string") return payload.message;
  return fallback;
}

function extractCode(payload) {
  if (!payload || typeof payload !== "object") return "";
  if (typeof payload.code === "string") return payload.code;
  if (payload.detail && typeof payload.detail === "object" && typeof payload.detail.code === "string") {
    return payload.detail.code;
  }
  return "";
}

async function parseResponse(response) {
  if (response.status === 204 || response.status === 205) return null;
  const type = response.headers.get("content-type") || "";
  const text = await response.text();
  if (!text) return null;
  if (type.includes("application/json") || text.trim().startsWith("{") || text.trim().startsWith("[")) {
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  }
  return text;
}

async function toApiError(response, payload) {
  return new ApiError(
    formatHttpErrorMessage(response.status, response.statusText, payload),
    {
      status: response.status,
      code: extractCode(payload),
      payload,
      kind: "http",
    },
  );
}

function withTimeoutSignal(signal) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", () => controller.abort(), { once: true });
  }
  return {
    signal: controller.signal,
    clear: () => window.clearTimeout(timer),
  };
}

/**
 * Fetches a fresh double-submit token from GET /auth/csrf and remembers it in
 * memory. The backend also sets the readable csrf_token cookie. Concurrent
 * callers share one request.
 */
export function syncCsrfToken() {
  if (csrfPromise) return csrfPromise;

  csrfPromise = (async () => {
    const timeout = withTimeoutSignal(null);
    let response;
    try {
      response = await fetch(buildUrl("/auth/csrf"), {
        method: "GET",
        credentials: "include",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal: timeout.signal,
      });
    } catch (error) {
      if (error && error.name === "AbortError") {
        throw new ApiError("The server took too long to respond. Please try again.", {
          kind: "timeout",
        });
      }
      throw new ApiError(connectionErrorMessage(), { kind: "network" });
    } finally {
      timeout.clear();
    }

    const data = await parseResponse(response);
    if (!response.ok) throw await toApiError(response, data);

    const fromBody =
      data && typeof data === "object" && typeof data.csrf_token === "string"
        ? data.csrf_token
        : "";
    const token = fromBody || readCookie(CSRF_COOKIE_NAME);
    if (token) csrfTokenMemory = token;
    return csrfTokenMemory;
  })().finally(() => {
    csrfPromise = null;
  });

  return csrfPromise;
}

export async function ensureCsrfToken() {
  const existing = getCsrfToken();
  if (existing) return existing;
  return syncCsrfToken();
}

let redirecting = false;

export function redirectToLogin() {
  if (redirecting) return;
  const here = window.location.pathname.split("/").pop() || "index.html";
  if (here === "login.html" || here === "register.html") return;
  redirecting = true;
  const next = `${here}${window.location.search || ""}`;
  window.location.assign(`login.html?redirect=${encodeURIComponent(next)}`);
}

let refreshPromise = null;

/**
 * Attempts to rotate the session cookies. Resolves true when the session is
 * usable again, false when the server rejected the refresh.
 * Network failures reject with an ApiError so callers can show a real outage.
 */
export function refreshSession() {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      let token = "";
      if (attempt === 0) {
        token = await ensureCsrfToken();
      } else {
        try {
          token = await syncCsrfToken();
        } catch {
          token = getCsrfToken();
        }
      }

      const headers = { Accept: "application/json" };
      if (token) headers[CSRF_HEADER_NAME] = token;

      const timeout = withTimeoutSignal(null);
      let response;
      try {
        response = await fetch(buildUrl("/auth/refresh"), {
          method: "POST",
          credentials: "include",
          headers,
          signal: timeout.signal,
        });
      } catch (error) {
        if (error && error.name === "AbortError") {
          throw new ApiError("The server took too long to respond.", { kind: "timeout" });
        }
        throw new ApiError(connectionErrorMessage(), { kind: "network" });
      } finally {
        timeout.clear();
      }

      const data = await parseResponse(response);
      if (response.ok) return true;

      const error = await toApiError(response, data);
      if (response.status === 403 && error.code === "csrf_failed" && attempt === 0) {
        continue;
      }
      return false;
    }
    return false;
  })().finally(() => {
    refreshPromise = null;
  });

  return refreshPromise;
}

/**
 * Core JSON/fetch wrapper. Returns the parsed body, or null for 204.
 */
export async function request(
  path,
  {
    method = "GET",
    body = null,
    headers = {},
    signal = null,
    redirectOn401 = true,
    retryOn401 = true,
    csrfRetried = false,
  } = {},
) {
  const verb = String(method).toUpperCase();
  const finalHeaders = { Accept: "application/json", ...headers };
  let payload = body;

  if (body instanceof FormData) {
    payload = body;
  } else if (body !== null && body !== undefined && typeof body === "object") {
    finalHeaders["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  if (isUnsafe(verb)) {
    const token = await ensureCsrfToken();
    if (token) finalHeaders[CSRF_HEADER_NAME] = token;
  }

  const timeout = withTimeoutSignal(signal);

  let response;
  try {
    response = await fetch(buildUrl(path), {
      method: verb,
      credentials: "include",
      headers: finalHeaders,
      body: payload,
      signal: timeout.signal,
    });
  } catch (error) {
    if (error && error.name === "AbortError") {
      throw new ApiError("The server took too long to respond. Please try again.", {
        kind: "timeout",
      });
    }
    throw new ApiError(connectionErrorMessage(), { kind: "network" });
  } finally {
    timeout.clear();
  }

  const data = await parseResponse(response);

  if (response.ok) return data;

  const error = await toApiError(response, data);

  if (response.status === 403 && error.code === "csrf_failed" && isUnsafe(verb) && !csrfRetried) {
    try {
      const token = await syncCsrfToken();
      if (token) {
        return request(path, {
          method,
          body,
          headers,
          signal,
          redirectOn401,
          retryOn401,
          csrfRetried: true,
        });
      }
    } catch {
      // Fall through and report the original server error.
    }
  }

  if (response.status === 401) {
    const noRefresh = [
      "/auth/login",
      "/auth/register",
      "/auth/refresh",
      "/auth/logout",
    ].some((prefix) => path.startsWith(prefix));

    if (retryOn401 && !noRefresh) {
      let refreshed = false;
      try {
        refreshed = await refreshSession();
      } catch (refreshError) {
        if (redirectOn401) redirectToLogin();
        throw refreshError;
      }
      if (refreshed) {
        return request(path, {
          method,
          body,
          headers,
          signal,
          redirectOn401,
          retryOn401: false,
          csrfRetried,
        });
      }
    }

    if (redirectOn401) redirectToLogin();
  }

  throw error;
}

export const api = {
  get: (path, options = {}) => request(path, { ...options, method: "GET" }),
  post: (path, body, options = {}) => request(path, { ...options, method: "POST", body }),
  put: (path, body, options = {}) => request(path, { ...options, method: "PUT", body }),
  patch: (path, body, options = {}) => request(path, { ...options, method: "PATCH", body }),
  delete: (path, body, options = {}) => request(path, { ...options, method: "DELETE", body }),
};

function parseXhrResponse(xhr) {
  const type = xhr.getResponseHeader("content-type") || "";
  const text = xhr.responseText || "";
  if (!text) return null;
  if (type.includes("application/json") || text.trim().startsWith("{") || text.trim().startsWith("[")) {
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  }
  return text;
}

/**
 * Multipart upload through XMLHttpRequest so real progress can be reported.
 * Handles the same one-shot CSRF re-sync and 401 refresh flow as request().
 */
export async function uploadFile(
  path,
  file,
  {
    fieldName = "image",
    fields = {},
    onProgress = null,
    redirectOn401 = true,
    retryOn401 = true,
    csrfRetried = false,
  } = {},
) {
  const token = await ensureCsrfToken();

  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append(fieldName, file, file.name || "upload");
    for (const [key, value] of Object.entries(fields)) {
      if (value !== undefined && value !== null) form.append(key, String(value));
    }

    const xhr = new XMLHttpRequest();
    xhr.open("POST", buildUrl(path), true);
    xhr.withCredentials = true;
    xhr.timeout = UPLOAD_TIMEOUT_MS;
    xhr.setRequestHeader("Accept", "application/json");
    if (token) xhr.setRequestHeader(CSRF_HEADER_NAME, token);

    xhr.upload.addEventListener("progress", (event) => {
      if (!onProgress) return;
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      } else {
        onProgress(null);
      }
    });

    xhr.addEventListener("load", async () => {
      const data = parseXhrResponse(xhr);
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
        return;
      }

      const error = new ApiError(
        formatHttpErrorMessage(xhr.status, xhr.statusText, data, { upload: true }),
        {
          status: xhr.status,
          code: extractCode(data),
          payload: data,
          kind: "http",
        },
      );

      if (xhr.status === 403 && error.code === "csrf_failed" && !csrfRetried) {
        try {
          const refreshedToken = await syncCsrfToken();
          if (refreshedToken) {
            resolve(
              await uploadFile(path, file, {
                fieldName,
                fields,
                onProgress,
                redirectOn401,
                retryOn401,
                csrfRetried: true,
              }),
            );
            return;
          }
        } catch {
          // Fall through and report the original upload error.
        }
        reject(error);
        return;
      }

      if (xhr.status === 401) {
        if (retryOn401) {
          try {
            const refreshed = await refreshSession();
            if (refreshed) {
              resolve(
                await uploadFile(path, file, {
                  fieldName,
                  fields,
                  onProgress,
                  redirectOn401,
                  retryOn401: false,
                  csrfRetried,
                }),
              );
              return;
            }
          } catch (refreshError) {
            if (redirectOn401) redirectToLogin();
            reject(refreshError);
            return;
          }
        }
        if (redirectOn401) redirectToLogin();
      }

      reject(error);
    });

    xhr.addEventListener("error", () => {
      reject(new ApiError(`Upload failed. ${connectionErrorMessage()}`, { kind: "network" }));
    });

    xhr.addEventListener("timeout", () => {
      reject(new ApiError("The upload timed out. Please try a smaller image.", { kind: "timeout" }));
    });

    xhr.addEventListener("abort", () => {
      reject(new ApiError("The upload was cancelled.", { kind: "aborted" }));
    });

    xhr.send(form);
  });
}

export function describeError(error) {
  if (error instanceof ApiError) return error.message;
  if (error && typeof error.message === "string" && error.message) return error.message;
  return "Something went wrong. Please try again.";
}
