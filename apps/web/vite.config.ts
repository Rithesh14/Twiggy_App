import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const headers = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Permissions-Policy": "microphone=(self), camera=(), geolocation=(self)",
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    headers,
    host: "127.0.0.1",
    strictPort: true,
    // Never serve the workspace root, which also contains private reference materials.
    fs: { allow: [".", "../../packages/contracts/dist", "../../node_modules"] },
    proxy: { "^/(healthz|readyz)$": "http://127.0.0.1:3000", "/api": "http://127.0.0.1:3000" },
  },
  preview: { headers, host: "127.0.0.1" },
});
