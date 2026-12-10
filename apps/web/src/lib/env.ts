const DEFAULT_DEV_API_URL = "http://localhost:8000";

export function getPublicApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (configured && configured.length > 0) {
    return configured.replace(/\/+$/, "");
  }
  if (process.env.NODE_ENV === "production") {
    throw new Error("NEXT_PUBLIC_API_BASE_URL must be configured in production.");
  }
  return DEFAULT_DEV_API_URL;
}

export function getServerApiBaseUrl(): string {
  const internal = process.env.API_INTERNAL_BASE_URL?.trim();
  if (internal && internal.length > 0) {
    return internal.replace(/\/+$/, "");
  }
  return getPublicApiBaseUrl();
}
