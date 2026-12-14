import "server-only";

export const BACKEND_API_BASE_URL =
  process.env.BACKEND_API_BASE_URL ??
  "http://127.0.0.1:8001/api/v1";
