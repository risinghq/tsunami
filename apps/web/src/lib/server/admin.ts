import { error } from "@sveltejs/kit";

import { ADMIN_EMAILS } from "$app/env/private";

interface Account {
  email: string;
  emailVerified: boolean;
}

/** A password account's email is never verified, so only a Google or GitHub sign-in can be an admin. */
export function isAdmin(user: Account | undefined, adminEmails = ADMIN_EMAILS ?? ""): boolean {
  if (user?.emailVerified !== true) return false;
  const email = user.email.trim().toLowerCase();
  return adminEmails
    .split(",")
    .map((entry) => entry.trim().toLowerCase())
    .some((entry) => entry !== "" && entry === email);
}

/** The signed-in admin. Others get a 404, not a 403, so the page does not tell them it exists. */
export function requireAdmin(user: App.Locals["user"]) {
  if (user === undefined || !isAdmin(user)) error(404, "Página no encontrada");
  return user;
}

/** What a page may show about the signed-in user. */
export function viewer(user: Account & { name: string }) {
  return { name: user.name, email: user.email, admin: isAdmin(user) };
}
