#!/usr/bin/env bun
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { $ } from "bun";

const SCHEMA_JSON = "libs/api-client/openapi.json";
const TYPES_OUT = "libs/api-client/src/generated/schema.ts";

// check:client runs this script, and a check must leave a current file untouched.
async function writeIfChanged(path: string, content: string) {
  const file = Bun.file(path);
  if ((await file.exists()) && (await file.text()) === content) return;
  await Bun.write(path, content);
}

console.log("→ exporting OpenAPI schema from FastAPI…");
const openapi = await $`uv run python scripts/export_openapi.py`.text();
await writeIfChanged(SCHEMA_JSON, openapi);

console.log("→ generating TypeScript types…");
const scratch = await mkdtemp(join(tmpdir(), "gen-client-"));
try {
  const types = join(scratch, "schema.ts");
  await $`bun x openapi-typescript ${SCHEMA_JSON} -o ${types}`;
  await writeIfChanged(TYPES_OUT, await Bun.file(types).text());
} finally {
  await rm(scratch, { recursive: true, force: true });
}

console.log(`✓ ${TYPES_OUT} is current`);
