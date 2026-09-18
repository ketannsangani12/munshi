/**
 * Typed, validated access to build-time environment variables.
 * Add new `VITE_*` variables here rather than reading `import.meta.env` ad hoc.
 */

function readApiBaseUrl(): string {
  const value = import.meta.env.VITE_API_BASE_URL;
  if (!value) {
    console.warn(
      "VITE_API_BASE_URL is not set. Falling back to http://localhost:8000/api. " +
        "Copy frontend/.env.example to frontend/.env to configure it.",
    );
    return "http://localhost:8000/api";
  }
  return value.replace(/\/+$/, "");
}

export const API_BASE_URL = readApiBaseUrl();
