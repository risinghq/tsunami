import { describe, expect, it } from "vitest";

import { setupCommand, updateCommand, WORKER_IMAGE } from "./machine-setup";

/** The `-e` settings a docker command passes, as the container would see them. */
function env(command: string): Record<string, string> {
  return Object.fromEntries(
    [...command.matchAll(/-e (\w+)=(\S+)/gu)].map(([, key, value]) => [key, value]),
  );
}

describe("setupCommand", () => {
  it("points a new worker at this site's worker routes with its code", () => {
    const command = setupCommand("tse_abc", "https://tsunami.example/some/page");
    expect(env(command)).toMatchObject({
      TSDHN_WORKER_API_URL: "https://tsunami.example/api/worker",
      TSDHN_ENROLLMENT_CODE: "tse_abc",
    });
    expect(command.trimEnd().endsWith(WORKER_IMAGE)).toBe(true);
  });

  it("is one line, since bash and PowerShell share no continuation character", () => {
    expect(setupCommand("tse_abc", "http://localhost:5174")).not.toMatch(/[\n\\`]/u);
  });
});

describe("updateCommand", () => {
  it("pulls the image and restarts the worker on its stored token, without a code", () => {
    const lines = updateCommand("https://tsunami.example").split("\n");
    expect(lines[0]).toBe(`docker pull ${WORKER_IMAGE}`);
    expect(lines[1]).toBe("docker rm -f tsdhn-worker");
    expect(lines).toHaveLength(3);
    expect(env(lines[2] ?? "")).toEqual({
      TSDHN_WORKER_API_URL: "https://tsunami.example/api/worker",
      TSDHN_WORKER_NAME: '"$(hostname)"',
    });
  });
});
