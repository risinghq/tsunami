<script lang="ts">
  import { beforeNavigate } from "$app/navigation";
  import { page } from "$app/state";
  import { Dialog } from "bits-ui";

  import favicon from "#lib/assets/favicon.svg";
  import Button from "#lib/components/ui/Button.svelte";
  import { signOut } from "#lib/sign-out.js";

  import type { Viewer } from "./AppHeader.svelte";

  let { user }: { user: Viewer | null } = $props();

  let open = $state(false);
  let sheet = $state<HTMLElement | null>(null);

  // The sheet takes the focus itself, so no link in it looks chosen when it opens.
  function focusSheet(event: Event) {
    event.preventDefault();
    sheet?.focus();
  }

  const links = $derived([
    { label: "Nueva simulación", note: "Calcule cuándo llega la ola a cada puerto", href: "/new" },
    ...(user ? [{ label: "Simulaciones", note: "Las suyas y su avance", href: "/simulations" }] : []),
    { label: "Sismos", note: "Los más recientes, con su pronóstico", href: "/events" },
    { label: "Galería", note: "Simulaciones publicadas", href: "/gallery" },
    { label: "Documentación", note: "Cómo se calcula y qué tan bien acierta", href: "/docs" },
  ]);

  const accountLinks = $derived([
    { label: "Aportar un equipo", href: "/machines" },
    ...(user?.admin ? [{ label: "Administración", href: "/admin" }] : []),
  ]);

  const signIn = $derived(`/login?redirectTo=${encodeURIComponent(page.url.pathname + page.url.search)}`);

  function current(href: string) {
    return page.url.pathname.startsWith(href) ? "page" : undefined;
  }

  beforeNavigate(() => {
    open = false;
  });
</script>

{#snippet icon(d: string)}
  <svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">
    <path {d} stroke-linecap="round" />
  </svg>
{/snippet}

<Dialog.Root bind:open>
  <Dialog.Trigger class="phone-menu-toggle" aria-label="Abrir el menú">{@render icon("M3 7h14M3 13h14")}</Dialog.Trigger>
  <Dialog.Portal>
    <Dialog.Content bind:ref={sheet} onOpenAutoFocus={focusSheet} class="phone-menu">
      <Dialog.Title class="sr-only">Menú</Dialog.Title>
      <div class="top">
        <a href="/" class="brand t-label-lg" aria-label="Tsunami, inicio">
          <img src={favicon} alt="" width="24" height="24" />
          Tsunami
        </a>
        <Dialog.Close class="phone-menu-toggle" aria-label="Cerrar el menú">
          {@render icon("m5 5 10 10M15 5 5 15")}
        </Dialog.Close>
      </div>

      <nav aria-label="Menú">
        {#each links as link (link.href)}
          <a href={link.href} class="place" aria-current={current(link.href)}>
            <span class="t-label-lg name">{link.label}</span>
            <span class="t-body-sm note">{link.note}</span>
          </a>
        {/each}
      </nav>

      <div class="account">
        {#if user}
          <p class="t-body-sm note email">{user.email}</p>
          {#each accountLinks as link (link.href)}
            <a href={link.href} class="row t-label-md" aria-current={current(link.href)}>{link.label}</a>
          {/each}
          <button type="button" class="row t-label-md" onclick={signOut}>Cerrar sesión</button>
        {:else}
          <Button href="/signup">Crear cuenta</Button>
          <Button href={signIn} variant="secondary">Iniciar sesión</Button>
        {/if}
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>

<style>
  :global(.phone-menu-toggle) {
    display: inline-flex;
    width: 44px;
    height: 44px;
    flex: none;
    align-items: center;
    justify-content: center;
    border-radius: 8px;
    color: var(--ink);
    transition:
      background-color 0.15s,
      scale 0.1s;
  }

  :global(.phone-menu-toggle:active) {
    background: var(--ink-alpha-7);
    scale: 0.96;
  }

  /* Global because the dialog renders in a portal, outside this component's scope. */
  :global(.phone-menu) {
    position: fixed;
    inset: 0;
    z-index: 120;
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    overscroll-behavior: contain;
    outline: none;
    background: var(--background-base);
    padding: 0 16px 16px;
    animation: phone-menu-in 0.2s var(--ease-disclosure);
  }

  :global(.phone-menu[data-state="closed"]) {
    animation: phone-menu-out 0.12s var(--ease-panel) forwards;
  }

  .top {
    display: flex;
    min-height: var(--app-header-height);
    align-items: center;
    justify-content: space-between;
    margin-right: -4px;
  }

  .brand {
    display: flex;
    min-height: 44px;
    align-items: center;
    gap: 8px;
  }

  nav {
    margin-top: 8px;
  }

  .place {
    display: flex;
    min-height: 72px;
    flex-direction: column;
    justify-content: center;
    gap: 2px;
    border-bottom: 1px solid var(--border-faint);
    padding-block: 12px;
  }

  .name {
    font-size: 20px;
    line-height: 28px;
  }

  .place[aria-current="page"] .name,
  .row[aria-current="page"] {
    color: var(--tide-ink);
  }

  .place:active,
  .row:active {
    background: var(--ink-alpha-4);
  }

  .note {
    color: var(--ink-alpha-64);
  }

  .account {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-top: auto;
    padding-top: 24px;
  }

  .email {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .row {
    display: flex;
    min-height: 44px;
    align-items: center;
    text-align: left;
  }

  @keyframes -global-phone-menu-in {
    from {
      opacity: 0;
      transform: translateY(-8px);
    }
  }

  @keyframes -global-phone-menu-out {
    to {
      opacity: 0;
    }
  }

  @media (min-width: 768px) {
    :global(.phone-menu-toggle),
    :global(.phone-menu) {
      display: none;
    }
  }
</style>
