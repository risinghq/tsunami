<script lang="ts">
  import { page } from "$app/state";

  import favicon from "#lib/assets/favicon.svg";
  import CornerConnector from "#lib/components/CornerConnector.svelte";
  import PhoneMenu from "#lib/components/PhoneMenu.svelte";
  import Button from "#lib/components/ui/Button.svelte";

  import type { Viewer } from "./AppHeader.svelte";

  let { user }: { user: Viewer | null } = $props();

  const links = [
    { label: "Sismos", href: "/events" },
    { label: "Documentación", href: "/docs" },
  ];

  let scrollY = $state(0);

  const compact = $derived(scrollY > 8);
  const signIn = $derived(`/login?redirectTo=${encodeURIComponent(page.url.pathname + page.url.search)}`);

  function current(href: string) {
    return page.url.pathname.startsWith(href) ? "page" : undefined;
  }
</script>

<svelte:window bind:scrollY />

<!-- The header stays fixed while it compacts. The spacer preserves its layout height. -->
<header class="header" data-compact={compact ? "" : undefined}>
  <nav class="bar" aria-label="Principal">
    <a href="/" class="brand t-label-lg" aria-label="Tsunami, inicio">
      <img src={favicon} alt="" width="24" height="24" />
      <span class="brand-name">Tsunami</span>
    </a>

    <div class="links">
      {#each links as link (link.href)}
        <a href={link.href} class="link t-label-md" aria-current={current(link.href)}>{link.label}</a>
      {/each}
    </div>

    <div class="actions">
      {#if user}
        <Button href="/simulations">Abrir la app</Button>
      {:else}
        <Button href={signIn} variant="tertiary" class="sign-in">Iniciar sesión</Button>
        <Button href="/signup">Crear cuenta</Button>
      {/if}
      <PhoneMenu {user} />
    </div>

    <CornerConnector class="connector start" />
    <CornerConnector class="connector end" />
  </nav>
  <div class="rule" aria-hidden="true"></div>
</header>
<div class="spacer" aria-hidden="true"></div>

<style>
  .header {
    --bar-height: var(--header-height);
    position: fixed;
    inset: 0 0 auto;
    z-index: 101;
    background: var(--background-base);
  }

  .header[data-compact] {
    --bar-height: 72px;
  }

  .bar {
    position: relative;
    display: flex;
    width: min(100% - 32px, var(--container-width));
    height: var(--bar-height);
    align-items: center;
    gap: 4px;
    margin-inline: auto;
    padding-inline: 8px 0;
    transition: height 0.2s var(--ease-panel);
  }

  .bar::before {
    content: "";
    position: absolute;
    inset: 0;
    border-inline: 1px solid var(--border-faint);
    pointer-events: none;
  }

  .rule {
    position: absolute;
    right: 0;
    bottom: -1px;
    left: 0;
    height: 1px;
    background: var(--border-faint);
  }

  :global(.connector) {
    position: absolute;
    bottom: -11px;
    contain: layout paint;
  }

  :global(.connector.start) {
    left: -10.5px;
  }

  :global(.connector.end) {
    right: -10.5px;
  }

  .spacer {
    height: var(--header-height);
  }

  .brand {
    display: flex;
    min-height: 44px;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
    margin-inline: -8px 4px;
    border-radius: 8px;
    padding-inline: 8px 4px;
  }

  .brand:hover {
    color: var(--tide-ink);
  }

  .link,
  .actions :global(.button) {
    font-size: 14px;
    line-height: 20px;
  }

  .link {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    justify-content: center;
    border-radius: 8px;
    padding-inline: 10px;
    color: var(--ink-alpha-64);
    transition:
      color 0.15s,
      background-color 0.15s,
      scale 0.1s;
  }

  .link:hover,
  .link[aria-current="page"] {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  .link:active {
    background: var(--ink-alpha-7);
    scale: 0.98;
  }

  .links {
    display: none;
    gap: 4px;
  }

  .actions {
    display: flex;
    align-items: center;
    gap: 4px;
    margin-left: auto;
  }

  .actions :global(.sign-in) {
    display: none;
  }

  @media (max-width: 359px) {
    .brand-name {
      display: none;
    }
  }

  @media (min-width: 768px) {
    .bar {
      padding-inline: 16px;
    }

    .brand {
      min-height: 32px;
      margin-inline: 0 8px;
      padding-inline: 4px;
    }

    .links {
      display: flex;
    }

    .link {
      min-height: 32px;
    }

    .actions {
      gap: 8px;
    }

    .actions :global(.sign-in) {
      display: inline-flex;
    }
  }

  @media (min-width: 996px) {
    .bar {
      padding-inline: 56px;
    }
  }
</style>
