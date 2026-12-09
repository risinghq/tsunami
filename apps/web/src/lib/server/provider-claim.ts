/** The Better Auth internal adapter calls a provider claim needs. */
export type ClaimAdapter = {
  findUserById(id: string): Promise<{ emailVerified: boolean } | null>;
  findAccounts(userId: string): Promise<{ id: string; providerId: string }[]>;
  deleteAccount(id: string): Promise<void>;
  deleteUserSessions(userId: string): Promise<void>;
};

/**
 * Runs before Better Auth stores a sign-in account. When a provider account
 * joins a user whose email nobody has verified, the provider is the first to
 * prove who owns that address; whoever set the password is not. So the
 * password and every open session go, and only the provider's owner keeps the
 * account.
 */
export async function dropUnprovenPassword(
  account: { providerId: string; userId: string },
  adapter: ClaimAdapter,
): Promise<void> {
  if (account.providerId === "credential") return;
  const user = await adapter.findUserById(account.userId);
  if (user === null || user.emailVerified) return;
  const accounts = await adapter.findAccounts(account.userId);
  const passwords = accounts.filter((existing) => existing.providerId === "credential");
  if (passwords.length === 0) return;
  await Promise.all(passwords.map((password) => adapter.deleteAccount(password.id)));
  await adapter.deleteUserSessions(account.userId);
}
