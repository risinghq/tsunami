<script lang="ts">
  import { DOC_SECTIONS } from "#lib/docs.js";

  let { current }: { current: string | undefined } = $props();
</script>

<nav aria-label="Documentación">
  {#each DOC_SECTIONS as section (section.title)}
    <div>
      <p class="t-label-md">{section.title}</p>
      <ul>
        {#each section.pages as link (link.href)}
          <li>
            <a href={link.href} class="t-label-md" aria-current={current === link.href ? "page" : undefined}
              >{link.title}</a
            >
          </li>
        {/each}
      </ul>
    </div>
  {/each}
</nav>

<style>
  nav {
    display: flex;
    flex-direction: column;
    gap: 24px;
  }

  p {
    margin-bottom: 4px;
    padding-inline: 10px;
  }

  a {
    display: flex;
    min-height: 44px;
    align-items: center;
    border-radius: 8px;
    padding-inline: 10px;
    color: var(--ink-alpha-64);
    font-weight: 400;
    transition:
      background-color 150ms var(--ease-disclosure),
      color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    a:hover {
      background: var(--ink-alpha-4);
      color: var(--ink);
    }
  }

  a[aria-current="page"] {
    background: var(--tide-6);
    color: var(--tide-ink);
  }

  @media (min-width: 900px) {
    a {
      min-height: 32px;
    }
  }
</style>
