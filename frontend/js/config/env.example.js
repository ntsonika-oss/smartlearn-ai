// Copy this file to frontend/js/config/env.js and fill in your Firebase Web App credentials.
// NEVER commit env.js with production credentials if you keep private keys elsewhere;
// Firebase Web API keys identify your Firebase project, while Firestore/Backend access
// is strictly enforced by Firebase Auth ID tokens and Firestore Security Rules.

export const SMARTLEARN_CONFIG = {
  API_BASE_URL: "http://localhost:8000/api/v1",
  FIREBASE: {
    apiKey: "YOUR_FIREBASE_WEB_API_KEY",
    authDomain: "your-project-id.firebaseapp.com",
    projectId: "your-project-id",
    storageBucket: "your-project-id.firebasestorage.app",
    messagingSenderId: "YOUR_MESSAGING_SENDER_ID",
    appId: "YOUR_FIREBASE_APP_ID",
  },
};
