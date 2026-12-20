/**
 * SkinWise frontend configuration.
 *
 * The API base URL can be overridden without editing this file by setting
 * <html data-api-base="https://api.example.com"> or by defining
 * window.SKINWISE_API_BASE before the module scripts load.
 */

const DEFAULT_API_BASE_URL = "http://localhost:8000";

function resolveApiBaseUrl() {
  const fromDocument = document.documentElement.dataset.apiBase;
  const fromWindow = window.SKINWISE_API_BASE;
  const configured = (fromDocument || fromWindow || DEFAULT_API_BASE_URL).trim();
  return configured.replace(/\/+$/, "");
}

export const API_BASE_URL = resolveApiBaseUrl();
export const API_PREFIX = "/api/v1";

export const APP_NAME = "SkinWise";

export const REQUEST_TIMEOUT_MS = 30_000;
export const UPLOAD_TIMEOUT_MS = 120_000;
export const UPLOAD_PROGRESS_LIMIT_MS = 90_000;

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_UPLOAD_LABEL = "10 MB";

export const ACCEPTED_IMAGE_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
];

export const ACCEPTED_IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"];

export const PASSWORD_MIN_LENGTH = 10;

export const CSRF_COOKIE_NAME = "csrf_token";
export const CSRF_HEADER_NAME = "X-CSRF-Token";

export const UNSAFE_METHODS = ["POST", "PUT", "PATCH", "DELETE"];

export const PAGE_ROUTES = {
  landing: { title: "SkinWise — Considered skincare guidance", auth: false },
  register: { title: "Create your account — SkinWise", guestOnly: true },
  login: { title: "Sign in — SkinWise", guestOnly: true },
  onboarding: { title: "Your skin profile — SkinWise", auth: true },
  dashboard: { title: "Dashboard — SkinWise", auth: true },
  analysis: { title: "New analysis — SkinWise", auth: true },
  history: { title: "Analysis history — SkinWise", auth: true },
  recommendations: { title: "Recommendations — SkinWise", auth: true },
  routine: { title: "Routine builder — SkinWise", auth: true },
  settings: { title: "Settings — SkinWise", auth: true },
};
