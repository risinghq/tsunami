<script lang="ts" module>
  export interface Viewer {
    name: string;
    email: string;
    admin: boolean;
  }
</script>

<script lang="ts">
  import { goto, invalidateAll } from "$app/navigation";
  import { page } from "$app/state";
  import { DropdownMenu } from "bits-ui";

  import favicon from "#lib/assets/favicon.svg";
  import { authClient } from "#lib/auth-client.js";
  import Button from "#lib/components/ui/Button.svelte";

  /** Null on a public data page read without signing in. */
  let { user }: { user: Viewer | null } = $props();

  const links = $derived([
    ...(user ? [{ label: "Simulaciones", href: "/simulations" }] : []),
    { label: "Sismos", href: "/quakes" },
    { label: "Pronósticos", href: "/forecasts" },
  ]);

  // Account pages sit in the avatar menu on every width; the bar keeps places a user visits daily.
  const accountLinks = $derived([
    { label: "Aportar un equipo", href: "/machines" },
    ...(user?.admin ? [{ label: "Administración", href: "/admin" }] : []),
  ]);

  const initial = $derived(user ? (user.name || user.email).trim().charAt(0).toUpperCase() : "");
  const signIn = $derived(`/login?redirectTo=${encodeURIComponent(page.url.pathname + page.url.search)}`);

  function current(href: string) {
    return page.url.pathname.startsWith(href) ? "page" : undefined;
  }

  async function signOut() {
    await authClient.signOut();
    await invalidateAll();
    await goto("/");
  }
</script>

<header class="app-header">
  <nav class="bar" aria-label="Aplicación">
    <a href="/" class="brand t-label-lg" aria-label="Tsunami, sitio público">
      <img src={favicon} alt="" width="22" height="22" />
      <span class="brand-name">Tsunami</span>
    </a>

    <div class="links">
      {#each links as link (link.href)}
        <a href={link.href} class="link t-label-md" aria-current={current(link.href)}>{link.label}</a>
      {/each}
    </div>

    <div class="end">
      <a href="/docs" class="link docs t-label-md">Documentación</a>
      {#if user}
        <Button href="/new" class="new" aria-current={current("/new")}>Nueva simulación</Button>
      {:else}
        <Button href={signIn} class="new">Iniciar sesión</Button>
        <DropdownMenu.Root>
          <DropdownMenu.Trigger class="menu-button t-label-md">Menú</DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="end" sideOffset={8} preventScroll={false} class="menu">
              {#each links as link (link.href)}
                <DropdownMenu.Item onSelect={() => goto(link.href)} class="menu-item t-label-md">
                  {link.label}
                </DropdownMenu.Item>
              {/each}
              <DropdownMenu.Item onSelect={() => goto("/docs")} class="menu-item t-label-md">
                Documentación
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      {/if}
      {#if user}
      <DropdownMenu.Root>
        <DropdownMenu.Trigger class="avatar t-label-md" aria-label="Cuenta de {user.email}">
          {initial}
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={8} preventScroll={false} class="menu">
            <p class="t-body-sm menu-note">{user.email}</p>
            <!-- On a phone the bar shows no links, so the menu carries them. -->
            <div class="phone-links">
              {#each links as link (link.href)}
                <DropdownMenu.Item onSelect={() => goto(link.href)} class="menu-item t-label-md">
                  {link.label}
                </DropdownMenu.Item>
              {/each}
              <DropdownMenu.Item onSelect={() => goto("/docs")} class="menu-item t-label-md">
                Documentación
              </DropdownMenu.Item>
            </div>
            {#each accountLinks as link (link.href)}
              <DropdownMenu.Item onSelect={() => goto(link.href)} class="menu-item t-label-md">
                {link.label}
              </DropdownMenu.Item>
            {/each}
            <DropdownMenu.Separator class="menu-separator" />
            <DropdownMenu.Item onSelect={signOut} class="menu-item t-label-md">Cerrar sesión</DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      {/if}
    </div>
  </nav>
</header>

<style>
  .app-header {
    position: sticky;
    top: 0;
    z-index: 101;
    box-sizing: border-box;
    height: var(--app-header-height);
    border-bottom: 1px solid var(--border-faint);
    background: var(--background-base);
  }

  .bar {
    display: flex;
    height: 100%;
    align-items: center;
    gap: 4px;
    padding-inline: 8px 12px;
  }

  .brand {
    display: flex;
    min-height: 44px;
    align-items: center;
    gap: 8px;
    margin-right: 12px;
    border-radius: 8px;
    padding-inline: 8px;
  }

  .brand:hover {
    color: var(--tide-ink);
  }

  .brand-name {
    display: none;
  }

  .links {
    display: none;
    gap: 2px;
  }

  .link,
  .end :global(.avatar),
  .end :global(.menu-button) {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    justify-content: center;
    border-radius: 8px;
    padding-inline: 10px;
    font-size: 14px;
    line-height: 20px;
    color: var(--ink-alpha-64);
    transition:
      color 0.15s,
      background-color 0.15s,
      scale 0.1s;
  }

  .link:hover,
  .link[aria-current="page"],
  .end :global(.avatar:hover),
  .end :global(.avatar[data-state="open"]),
  .end :global(.menu-button:hover),
  .end :global(.menu-button[data-state="open"]) {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  .link:active,
  .end :global(.avatar:active),
  .end :global(.menu-button:active) {
    background: var(--ink-alpha-7);
    scale: 0.98;
  }

  .end {
    display: flex;
    align-items: center;
    gap: 4px;
    margin-left: auto;
  }

  .docs {
    display: none;
  }

  .end :global(.new) {
    margin-right: 4px;
  }

  .end :global(.avatar) {
    width: 44px;
    padding: 0;
    border: 1px solid var(--border-muted);
    border-radius: 999px;
    background: var(--surface);
    color: var(--ink);
  }

  @media (min-width: 768px) {
    .brand-name,
    .docs {
      display: inline-flex;
    }

    .links {
      display: flex;
    }

    .brand,
    .link {
      min-height: 32px;
    }

    .end :global(.avatar) {
      width: 32px;
      min-height: 32px;
    }

    :global(.phone-links),
    .end :global(.menu-button) {
      display: none;
    }
  }
</style>
