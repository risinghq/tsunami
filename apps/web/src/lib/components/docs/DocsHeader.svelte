<script lang="ts">
  import favicon from "#lib/assets/favicon.svg";
  import DocsSearch from "#lib/components/docs/DocsSearch.svelte";
  import PhoneMenu from "#lib/components/PhoneMenu.svelte";
  import Button from "#lib/components/ui/Button.svelte";

  import type { Viewer } from "../AppHeader.svelte";

  let { user }: { user: Viewer | null } = $props();
</script>

<header>
  <div class="brand t-label-lg">
    <a href="/" aria-label="Tsunami, inicio"><img src={favicon} alt="" width="22" height="22" /></a>
    <a href="/docs">Documentación</a>
  </div>
  <div class="search"><DocsSearch /></div>
  <nav aria-label="Principal">
    <a href="/events" class="link t-label-md">Sismos</a>
    <Button href="/new" variant="secondary" class="simulate">Simular</Button>
    <PhoneMenu {user} />
  </nav>
</header>

<style>
  header {
    position: sticky;
    top: 0;
    z-index: 101;
    display: grid;
    box-sizing: border-box;
    height: var(--app-header-height);
    grid-template-columns: auto 1fr auto;
    align-items: center;
    gap: 8px;
    border-bottom: 1px solid var(--border-faint);
    padding-inline: 8px 12px;
    background: var(--background-base);
  }

  .brand,
  nav {
    display: flex;
    align-items: center;
    gap: 4px;
  }

  .brand a,
  .link {
    display: inline-flex;
    min-height: 44px;
    align-items: center;
    border-radius: 8px;
    padding-inline: 8px;
  }

  .brand img {
    flex: none;
  }

  .link {
    display: none;
    color: var(--ink-alpha-64);
  }

  .brand a:hover {
    color: var(--tide-ink);
  }

  .link:hover {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  .search {
    display: flex;
    justify-content: flex-end;
  }

  @media (min-width: 768px) {
    header {
      grid-template-columns: 1fr minmax(0, 420px) 1fr;
      padding-inline: 16px;
    }

    .search {
      justify-content: center;
    }

    nav {
      justify-content: flex-end;
    }

    .link {
      display: inline-flex;
      min-height: 36px;
    }
  }

  @media (max-width: 767px) {
    nav :global(.simulate) {
      display: none;
    }
  }
</style>
