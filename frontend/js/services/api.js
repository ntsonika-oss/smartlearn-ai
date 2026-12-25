import { getAppConfig } from "../config/firebase-config.js";
import { getIdToken } from "./auth.js";

const COLD_START_DELAYS_MS = [10000, 8000, 5000, 3000];

async function waitForColdStartRetry(attemptsLeft) {
  const delay = COLD_START_DELAYS_MS[attemptsLeft - 1] ?? 5000;
  await new Promise((resolve) => setTimeout(resolve, delay));
}

async function request(
  path,
  options = {},
  retryOn401 = true,
  forceRefreshToken = false,
  coldStartAttemptsLeft = COLD_START_DELAYS_MS.length
) {
  const config = await getAppConfig();
  const baseUrl = config.API_BASE_URL.replace(/\/$/, "");
  const token = await getIdToken(forceRefreshToken);
  const method = (options.method || "GET").toUpperCase();

  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers,
    });
  } catch {
    if (coldStartAttemptsLeft > 0 && method === "GET") {
      await waitForColdStartRetry(coldStartAttemptsLeft);
      return request(path, options, retryOn401, forceRefreshToken, coldStartAttemptsLeft - 1);
    }
    throw new Error(
      "Unable to reach the SmartLearn AI backend server. If the server is waking up from idle sleep, please wait 30 seconds and retry."
    );
  }

  if ((response.status === 502 || response.status === 504) && coldStartAttemptsLeft > 0 && method === "GET") {
    await waitForColdStartRetry(coldStartAttemptsLeft);
    return request(path, options, retryOn401, forceRefreshToken, coldStartAttemptsLeft - 1);
  }

  if (response.status === 401 && retryOn401) {
    const freshToken = await getIdToken(true);
    if (freshToken) {
      return request(path, options, false, false, 0);
    }
  }

  if (response.status === 204) {
    return null;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  } else {
    data = await response.text();
  }

  if (!response.ok) {
    const detail =
      (data && typeof data === "object" && (data.detail || data.message)) ||
      (typeof data === "string" && data) ||
      `Request failed (${response.status})`;
    throw new Error(detail);
  }

  return data;
}

export const api = {
  get: (path) => request(path, { method: "GET" }),
  post: (path, body) =>
    request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body ?? {}),
    }),
  patch: (path, body) =>
    request(path, {
      method: "PATCH",
      body: JSON.stringify(body ?? {}),
    }),
  put: (path, body) =>
    request(path, {
      method: "PUT",
      body: JSON.stringify(body ?? {}),
    }),
  delete: (path) => request(path, { method: "DELETE" }),
};
