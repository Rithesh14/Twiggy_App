import { defineConfig } from "@playwright/test";
import { authUrl, publicKey, runtimeUrl, webOrigin } from "./tests/integration/settings.ts";

const packaged = process.env.TWIGGY_RELEASE_E2E === "1";

export default defineConfig({
  testDir: "./tests/e2e",
  use: { baseURL: packaged ? "http://127.0.0.1:3010" : "http://127.0.0.1:5173" },
  webServer: packaged
    ? []
    : [
        {
          command: "pnpm start",
          url: "http://127.0.0.1:3000/healthz",
          env: {
            PORT: "3000",
            GENIE_LIVE: "false",
            TWIGGY_CLOCK_IST: "19:00",
            ...(process.env.TWIGGY_ACCOUNT_E2E === "1"
              ? {
                  DATABASE_URL: runtimeUrl,
                  SUPABASE_AUTH_URL: authUrl,
                  SUPABASE_PUBLIC_KEY: publicKey,
                  WEB_ORIGIN: webOrigin,
                }
              : {}),
          },
        },
        {
          command: "pnpm --filter @twiggy/web exec vite preview --port 5173 --strictPort",
          url: "http://127.0.0.1:5173",
        },
      ],
});
