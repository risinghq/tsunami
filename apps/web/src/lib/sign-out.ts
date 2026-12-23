import { goto, refreshAll } from "$app/navigation";

import { authClient } from "#lib/auth-client.js";

export async function signOut() {
  await authClient.signOut();
  await refreshAll();
  await goto("/");
}
