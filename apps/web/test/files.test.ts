import { fileURLToPath } from "node:url";
import { createServer, normalizePath } from "vite";
import { expect, test } from "vitest";

test("the development server cannot read files from the repository root", async ({
  onTestFinished,
}) => {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const server = await createServer({
    root,
    logLevel: "silent",
    server: { port: 0, host: "127.0.0.1" },
  });
  onTestFinished(() => server.close());
  await server.listen();
  const base = server.resolvedUrls?.local[0];
  if (!base) throw new Error("Vite did not bind a loopback URL");
  const outside = fileURLToPath(new URL("../../../ARCHITECTURE.md", import.meta.url));
  expect((await fetch(new URL("/src/main.tsx", base))).status).toBe(200);
  expect((await fetch(new URL(`/@fs/${normalizePath(outside)}`, base))).status).toBe(403);
});
