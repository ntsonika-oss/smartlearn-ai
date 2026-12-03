# Firebase Setup Guide

Follow these steps to connect SmartLearn AI to your Firebase project.

## 1. Create a Firebase Project

1. Go to the [Firebase Console](https://console.firebase.google.com/) and create a new project (e.g., `smartlearn-ai`).
2. Disable or enable Google Analytics as preferred.

## 2. Enable Firebase Authentication

1. Open **Build > Authentication > Get Started**.
2. Under **Sign-in method**, enable **Email/Password**.

## 3. Create Cloud Firestore Database

1. Open **Build > Firestore Database > Create database**.
2. Choose **Production mode** and select your closest region.
3. Deploy the security rules from `firebase/firestore.rules`:
   - Either via Firebase CLI: `firebase deploy --only firestore:rules,firestore:indexes`
   - Or paste the contents of `firebase/firestore.rules` in the **Firestore > Rules** tab.

## 4. Enable Firebase Cloud Storage

1. Open **Build > Storage > Get Started**.
2. Note your bucket name (e.g., `your-project-id.firebasestorage.app`).
3. Deploy or paste the rules from `firebase/storage.rules` into **Storage > Rules**.

## 5. Generate Frontend Web App Config

1. Open **Project Settings > General > Your apps > Add app > Web (`</>`)**.
2. Copy `frontend/js/config/env.example.js` to `frontend/js/config/env.js`.
3. Paste your `apiKey`, `authDomain`, `projectId`, `storageBucket`, `messagingSenderId`, and `appId`.

## 6. Generate Backend Service Account Key

1. Open **Project Settings > Service accounts > Generate new private key**.
2. Save the downloaded JSON as `backend/firebase-service-account.json` (already gitignored).
3. Configure `backend/.env` from `backend/.env.example`:
   ```env
   FIREBASE_SERVICE_ACCOUNT_PATH=./firebase-service-account.json
   FIREBASE_PROJECT_ID=your-project-id
   FIREBASE_STORAGE_BUCKET=your-project-id.firebasestorage.app
   ```
4. Never commit `firebase-service-account.json`, `.env`, or `frontend/js/config/env.js`.
