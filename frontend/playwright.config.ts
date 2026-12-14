import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests", workers: 1, timeout: 120000,
  use: {
    baseURL: "http://127.0.0.1:3011",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH } : {},
  },
  webServer: [
    { command: "../backend/.venv/bin/python ../backend/scripts/browser_backend.py", url: "http://127.0.0.1:8011/health", reuseExistingServer: false },
    { command: "npm run dev -- --hostname 127.0.0.1 --port 3011", url: "http://127.0.0.1:3011/login",
      env: { BACKEND_API_BASE_URL: "http://127.0.0.1:8011/api/v1", SESSION_COOKIE_SECURE: "false" },
      reuseExistingServer: false, timeout: 120000 },
  ],
});
