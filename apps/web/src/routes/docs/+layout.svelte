<script lang="ts">
  import { page } from "$app/state";

  import DocsContents from "#lib/components/docs/DocsContents.svelte";
  import DocsHeader from "#lib/components/docs/DocsHeader.svelte";
  import DocsOutline from "#lib/components/docs/DocsOutline.svelte";
  import DocsPager from "#lib/components/docs/DocsPager.svelte";
  import Prose from "#lib/components/docs/Prose.svelte";
  import { docAt } from "#lib/docs.js";

  let { data, children } = $props();

  const doc = $derived(docAt(page.url.pathname));

  let article: HTMLElement | undefined = $state();
</script>

<svelte:head><title>{doc.page ? `${doc.page.title} · ` : ""}Documentación · Tsunami</title></svelte:head>

<a href="#contenido" class="skip t-label-md">Saltar al contenido</a>
<DocsHeader signedIn={data.user !== null} />

<div class="shell">
  <!-- A phone shows the guide as a closed list above the text; keyed by path so it closes after a link. -->
  {#key page.url.pathname}
    <details>
      <summary class="t-label-md">{doc.page?.title ?? "Contenido"}</summary>
      <div class="folded"><DocsContents current={doc.page?.href} /></div>
    </details>
  {/key}
  <div class="contents"><DocsContents current={doc.page?.href} /></div>

  <main id="contenido">
    <article bind:this={article}>
      {#if doc.page}
        <p class="t-label-md group">{doc.section}</p>
        <h1 class="t-h4">{doc.page.title}</h1>
      {/if}
      <Prose>{@render children()}</Prose>
    </article>
    <DocsPager previous={doc.previous} next={doc.next} />
  </main>

  <div class="outline"><DocsOutline {article} /></div>
</div>

<style>
  .skip {
    position: fixed;
    top: 8px;
    left: 8px;
    z-index: 130;
    padding: 8px 12px;
    border: 1px solid var(--control-border);
    border-radius: 10px;
    background: var(--surface);
    color: var(--ink);
    transform: translateY(-64px);
  }

  .skip:focus {
    transform: none;
  }

  main {
    box-sizing: border-box;
    width: 100%;
    max-width: 800px;
    min-width: 0;
    margin-inline: auto;
    padding: 28px 16px 80px;
  }

  .group {
    margin-bottom: 6px;
    color: var(--tide-ink);
  }

  h1 {
    margin-bottom: 12px;
    text-wrap: balance;
  }

  .contents,
  .outline {
    display: none;
  }

  details {
    border-bottom: 1px solid var(--border-faint);
  }

  summary {
    display: flex;
    min-height: 48px;
    align-items: center;
    padding-inline: 16px;
    cursor: pointer;
    list-style: none;
  }

  summary::-webkit-details-marker {
    display: none;
  }

  summary::after {
    margin-left: auto;
    content: "+";
    color: var(--ink-alpha-64);
  }

  details[open] summary::after {
    content: "−";
  }

  .folded {
    padding: 4px 6px 16px;
  }

  @media (min-width: 900px) {
    .shell {
      display: grid;
      grid-template-columns: 264px minmax(0, 1fr);
    }

    details {
      display: none;
    }

    main {
      padding: 48px 40px 96px;
    }

    .contents,
    .outline {
      position: sticky;
      top: var(--app-header-height);
      box-sizing: border-box;
      max-height: calc(100dvh - var(--app-header-height));
      align-self: start;
      overflow-y: auto;
    }

    .contents {
      display: block;
      height: calc(100dvh - var(--app-header-height));
      border-right: 1px solid var(--border-faint);
      padding: 28px 12px;
    }
  }

  /* Below this width the outline would push the reading column under 60 characters. */
  @media (min-width: 1200px) {
    .shell {
      grid-template-columns: 264px minmax(0, 1fr) 248px;
    }

    .outline {
      display: block;
      padding: 52px 24px 28px 0;
    }
  }
</style>
