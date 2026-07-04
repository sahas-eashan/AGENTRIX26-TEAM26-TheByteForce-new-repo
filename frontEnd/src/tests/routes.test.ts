import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";

test("important tourism routes are registered for rendering", () => {
  const routeTree = readFileSync(resolve("src/routeTree.gen.ts"), "utf8");
  const importantRoutes = [
    "/",
    "/discover",
    "/destinations/$slug",
    "/experiences",
    "/map",
    "/planner",
    "/trips",
    "/trips/$tripId",
    "/trips/$tripId/live",
    "/alerts",
    "/stays",
    "/community",
  ];

  for (const path of importantRoutes) {
    assert.match(
      routeTree,
      new RegExp(`'${path.replaceAll("$", "\\$")}'`),
      `${path} should be present in route tree`,
    );
  }
});
