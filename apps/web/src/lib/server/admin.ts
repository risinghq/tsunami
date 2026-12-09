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

/** What a page may show about the signed-in user. */
export function viewer(user: Account & { name: string }) {
  return { name: user.name, email: user.email, admin: isAdmin(user) };
}
