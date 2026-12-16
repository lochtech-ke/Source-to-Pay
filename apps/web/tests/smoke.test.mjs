import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const webRoot = path.resolve(process.cwd());

test("All 14 required primary navigation routes exist in App Router", () => {
  const expectedRoutes = [
    "overview",
    "procurement",
    "suppliers",
    "purchase-orders",
    "invoices",
    "payments",
    "agents",
    "mandates",
    "policies",
    "risk",
    "reconciliation",
    "analytics",
    "audit",
    "administration",
    "profile",
  ];
  for (const route of expectedRoutes) {
    const pagePath = path.join(webRoot, "app", "(console)", route, "page.tsx");
    assert.equal(fs.existsSync(pagePath), true, `Missing console route: ${route}`);
  }
});

test("AppShell labels sandbox payment mode clearly", () => {
  const shellSrc = fs.readFileSync(path.join(webRoot, "components", "AppShell.tsx"), "utf8");
  assert.match(shellSrc, /Sandbox Payment Mode/i);
  assert.match(shellSrc, /Local Sandbox Simulator/i);
});
