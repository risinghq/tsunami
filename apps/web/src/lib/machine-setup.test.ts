import { execFileSync, spawnSync } from "node:child_process";
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { setupCommand } from "./machine-setup";

let bin: string;

function fake(name: string, script: string) {
  writeFileSync(join(bin, name), `#!/bin/sh\n${script}\n`);
  chmodSync(join(bin, name), 0o755);
}

/** The arguments of each `docker` call that `run` makes, in order. */
function dockerCalls(run: (env: NodeJS.ProcessEnv) => void): string[][] {
  const log = join(bin, "calls");
  writeFileSync(log, "");
  run({ ...process.env, PATH: `${bin}:${process.env.PATH}`, CALLS: log });
  return readFileSync(log, "utf8")
    .split("\n")
    .filter(Boolean)
    .map((line) => line.split("\0").slice(0, -1));
}

const settings = (call: string[]) => call.filter((_, index) => call[index - 1] === "-e");

beforeEach(() => {
  bin = mkdtempSync(join(tmpdir(), "machine-setup-"));
  fake("docker", String.raw`printf '%s\0' "$@" >> "$CALLS"; echo >> "$CALLS"`);
  fake("hostname", "echo pc-lab");
  // The supervisor loops for ever; its pause ends the test's run of it after one turn.
  fake("sleep", "kill $PPID");
});
afterEach(() => {
  rmSync(bin, { recursive: true });
});

describe("setupCommand", () => {
  const command = setupCommand("tse_abc", "https://tsunami.example/some/page");

  it("replaces the machine's worker with a supervisor that holds the code", () => {
    const calls = dockerCalls((env) => {
      execFileSync("bash", ["-c", command], { env });
    });

    const start = calls.at(-1) ?? [];
    expect(start.slice(0, 2)).toEqual(["run", "-d"]);
    expect(settings(start)).toEqual([
      "TSDHN_WORKER_API_URL=https://tsunami.example/api/worker",
      "TSDHN_ENROLLMENT_CODE=tse_abc",
      "TSDHN_WORKER_NAME=pc-lab",
    ]);
    // A token kept from an earlier enrollment would make the worker ignore the code.
    const removed = calls.slice(0, -1).find(([noun]) => noun === "volume");
    expect(removed).toContain("tsdhn-credential");
  });

  it("supervises: pulls the newest image, then runs it with the settings and no socket", () => {
    const setup = dockerCalls((env) => {
      execFileSync("bash", ["-c", command], { env });
    });
    const [shell = "", ...script] = setup.at(-1)?.slice(-3) ?? [];

    const calls = dockerCalls((env) => {
      spawnSync(shell, script, { env, timeout: 5000 });
    });

    const image = calls[0]?.at(-1);
    expect(calls[0]).toEqual(["pull", "-q", image]);
    const worker = calls.at(-1) ?? [];
    expect(worker[0]).toBe("run");
    expect(worker.at(-1)).toBe(image);
    expect(settings(worker)).toEqual(
      expect.arrayContaining([
        "TSDHN_WORKER_EXIT_ON_UPDATE=1",
        "TSDHN_WORKER_API_URL",
        "TSDHN_ENROLLMENT_CODE",
        "TSDHN_WORKER_NAME",
      ]),
    );
    expect(worker.join(" ")).not.toContain("docker.sock");
  });

  it("means the same in PowerShell, which has other escapes and drops inner quotes", () => {
    expect(command).not.toMatch(/[\n\\`]/u);
    expect(/'(.*)'/u.exec(command)?.[1]).not.toMatch(/["$]/u);
  });
});
