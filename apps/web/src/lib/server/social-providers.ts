export const PROVIDERS = ["google", "github"] as const;

export type Provider = (typeof PROVIDERS)[number];

/** Where Better Auth sends a browser to authorize; SvelteKit redirects only to listed origins. */
export const AUTHORIZE_ORIGINS = ["https://accounts.google.com", "https://github.com"];

interface Credentials {
  clientId?: string;
  clientSecret?: string;
}

type Configured = Partial<Record<Provider, { clientId: string; clientSecret: string }>>;

/** The providers whose client id and secret are both set, in the order of PROVIDERS. */
export function configuredProviders(candidates: Record<Provider, Credentials>): {
  config: Configured;
  names: Provider[];
} {
  const config: Configured = {};
  const names: Provider[] = [];
  for (const name of PROVIDERS) {
    const { clientId = "", clientSecret = "" } = candidates[name];
    if (clientId === "" || clientSecret === "") continue;
    config[name] = { clientId, clientSecret };
    names.push(name);
  }
  return { config, names };
}
