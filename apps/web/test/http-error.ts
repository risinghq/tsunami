import { isHttpError } from "@sveltejs/kit";

/** The status of the HTTP error that `run` ends with. */
export async function statusOf(run: unknown): Promise<number> {
  try {
    await run;
  } catch (caught) {
    if (isHttpError(caught)) return caught.status;
    throw caught;
  }
  throw new Error("expected an HTTP error");
}
