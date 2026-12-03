export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((email || "").trim());
}

export function validateRequired(value, label) {
  if (!value || !String(value).trim()) {
    return `${label} is required.`;
  }
  return null;
}

export function validatePassword(password) {
  if (!password || password.length < 8) {
    return "Password must be at least 8 characters long.";
  }
  return null;
}

export function validatePdfFile(file, maxMb = 15) {
  if (!file) return "Please select a PDF file to upload.";
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    return "Only PDF files (.pdf) are supported.";
  }
  if (file.size > maxMb * 1024 * 1024) {
    return `PDF size must not exceed ${maxMb} MB.`;
  }
  return null;
}
