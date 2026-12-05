/**
 * Build-time generator for frontend/js/config/env.js from environment variables.
 * Use in CI/CD or static hosting builds (e.g. Vercel / Netlify) where env.js is gitignored:
 *   node scripts/generate-frontend-env.mjs --strict
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..");
const outArg = process.argv.find((arg) => arg.startsWith("--out="));
const outFile = outArg
  ? path.resolve(process.cwd(), outArg.slice("--out=".length))
  : path.join(repoRoot, "frontend", "js", "config", "env.js");
const strict = process.argv.includes("--strict");

const apiBaseUrl = (
  process.env.API_BASE_URL ||
  process.env.SMARTLEARN_API_BASE_URL ||
  process.env.VITE_API_BASE_URL ||
  "http://localhost:8000/api/v1"
).replace(/\/+$/, "");

const firebaseConfig = {
  apiKey: process.env.FIREBASE_WEB_API_KEY || "",
  authDomain: process.env.FIREBASE_WEB_AUTH_DOMAIN || "",
  projectId: process.env.FIREBASE_WEB_PROJECT_ID || process.env.FIREBASE_PROJECT_ID || "",
  storageBucket: process.env.FIREBASE_WEB_STORAGE_BUCKET || process.env.FIREBASE_STORAGE_BUCKET || "",
  messagingSenderId: process.env.FIREBASE_WEB_MESSAGING_SENDER_ID || "",
  appId: process.env.FIREBASE_WEB_APP_ID || "",
};

const missing = [];
if (!process.env.API_BASE_URL && !process.env.SMARTLEARN_API_BASE_URL && !process.env.VITE_API_BASE_URL) {
  missing.push("API_BASE_URL (or VITE_API_BASE_URL)");
}
for (const [key, val] of Object.entries(firebaseConfig)) {
  if (!val) missing.push(`FIREBASE_WEB_${key.replace(/[A-Z]/g, (m) => `_${m}`).toUpperCase()}`);
}

if (strict && missing.length > 0) {
  console.error(`Missing required production frontend environment variables: ${missing.join(", ")}`);
  process.exit(1);
}

const fileContent = `// Generated at build time by scripts/generate-frontend-env.mjs
export const SMARTLEARN_CONFIG = ${JSON.stringify(
  {
    API_BASE_URL: apiBaseUrl,
    FIREBASE: firebaseConfig,
  },
  null,
  2
)};
`;

fs.writeFileSync(outFile, fileContent, "utf8");
console.log(`Generated ${path.relative(repoRoot, outFile)} for API_BASE_URL=${apiBaseUrl}`);
