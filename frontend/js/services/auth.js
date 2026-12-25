import { initializeApp, getApps } from "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js";
import {
  getAuth,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  sendPasswordResetEmail,
  signOut,
  updateProfile,
} from "https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js";

import { getAppConfig, isFirebaseConfigValid } from "../config/firebase-config.js";

let firebaseAuthInstance = null;

export async function initFirebaseClient() {
  const config = await getAppConfig();
  if (!isFirebaseConfigValid(config)) {
    return { configured: false, auth: null, config };
  }
  if (!firebaseAuthInstance) {
    const app = getApps().length ? getApps()[0] : initializeApp(config.FIREBASE);
    firebaseAuthInstance = getAuth(app);
  }
  return { configured: true, auth: firebaseAuthInstance, config };
}

export async function getIdToken(forceRefresh = false) {
  const { configured, auth } = await initFirebaseClient();
  if (!configured || !auth) {
    return null;
  }
  if (typeof auth.authStateReady === "function") {
    await auth.authStateReady();
  }
  if (!auth.currentUser) {
    return null;
  }
  return auth.currentUser.getIdToken(forceRefresh);
}

export async function waitForAuthState() {
  const { configured, auth } = await initFirebaseClient();
  if (!configured || !auth) {
    return { configured: false, user: null };
  }
  if (typeof auth.authStateReady === "function") {
    await auth.authStateReady();
    return { configured: true, user: auth.currentUser };
  }
  return new Promise((resolve) => {
    const unsub = onAuthStateChanged(auth, (user) => {
      unsub();
      resolve({ configured: true, user });
    });
  });
}

export async function requireAuthenticatedUser(loginPath = "./login.html") {
  const state = await waitForAuthState();
  if (!state.configured || !state.user) {
    window.location.href = loginPath;
    return null;
  }
  return state.user;
}

export async function loginWithEmail(email, password) {
  const { configured, auth } = await initFirebaseClient();
  if (!configured || !auth) {
    throw new Error("Firebase client configuration is missing. See frontend/js/config/env.example.js.");
  }
  const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
  return cred.user;
}

export async function registerWithEmail({ email, password, fullName }) {
  const { configured, auth } = await initFirebaseClient();
  if (!configured || !auth) {
    throw new Error("Firebase client configuration is missing. See frontend/js/config/env.example.js.");
  }
  const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
  if (fullName) {
    await updateProfile(cred.user, { displayName: fullName.trim() });
  }
  return cred.user;
}

export async function requestPasswordReset(email) {
  const { configured, auth } = await initFirebaseClient();
  if (!configured || !auth) {
    throw new Error("Firebase client configuration is missing.");
  }
  await sendPasswordResetEmail(auth, email.trim());
}

export async function logoutUser(redirectPath = "./login.html") {
  const { configured, auth } = await initFirebaseClient();
  if (configured && auth) {
    await signOut(auth);
  }
  window.location.href = redirectPath;
}

export function mapFirebaseAuthError(error) {
  const code = error?.code || "";
  const map = {
    "auth/invalid-credential":
      "Invalid email or password. Please double-check your spelling, click 'Create a student account' if you are new, or use 'Forgot password?' to reset it.",
    "auth/user-not-found": "No account found with this email.",
    "auth/wrong-password": "Incorrect password.",
    "auth/email-already-in-use": "An account with this email already exists.",
    "auth/weak-password": "Password is too weak. Use at least 8 characters.",
    "auth/too-many-requests": "Too many attempts. Please wait a moment and try again.",
    "auth/network-request-failed": "Network error while contacting Firebase Authentication.",
  };
  return map[code] || error?.message || "Authentication failed.";
}
