const DEFAULT_CONFIG = {
  API_BASE_URL: "http://localhost:8000/api/v1",
  FIREBASE: {
    apiKey: "",
    authDomain: "",
    projectId: "",
    storageBucket: "",
    messagingSenderId: "",
    appId: "",
  },
};

let cachedConfig = null;

export async function getAppConfig() {
  if (cachedConfig) return cachedConfig;

  let loaded = null;
  if (typeof window !== "undefined" && window.__SMARTLEARN_CONFIG__) {
    loaded = window.__SMARTLEARN_CONFIG__;
  } else {
    try {
      const mod = await import("./env.js");
      loaded = mod.SMARTLEARN_CONFIG || null;
    } catch {
      loaded = null;
    }
  }

  cachedConfig = {
    API_BASE_URL: loaded?.API_BASE_URL || DEFAULT_CONFIG.API_BASE_URL,
    FIREBASE: {
      ...DEFAULT_CONFIG.FIREBASE,
      ...(loaded?.FIREBASE || {}),
    },
  };
  return cachedConfig;
}

export function isFirebaseConfigValid(config) {
  const fb = config?.FIREBASE || {};
  return Boolean(
    fb.apiKey &&
      !fb.apiKey.startsWith("YOUR_") &&
      fb.projectId &&
      !fb.projectId.startsWith("your-") &&
      fb.appId &&
      !fb.appId.startsWith("YOUR_")
  );
}
