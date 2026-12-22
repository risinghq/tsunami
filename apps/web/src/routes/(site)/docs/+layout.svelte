<script lang="ts">
  import { page } from "$app/state";

  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import { DOC_SECTIONS, docAt, headingId } from "#lib/docs.js";

  let { children } = $props();

  const doc = $derived(docAt(page.url.pathname));

  let article: HTMLElement | undefined = $state();
  let sections: { id: string; text: string }[] = $state([]);
  let active = $state("");

  function current(href: string) {
    return doc.page?.href === href ? "page" : undefined;
  }

  // The outline reads the rendered page's h2s, so a page only writes headings. It reruns on each navigation.
  $effect(() => {
    void page.url.pathname;
    if (!article) return;
    const headings = [...article.querySelectorAll("h2")];
    for (const heading of headings) heading.id ||= headingId(heading.textContent ?? "");
    sections = headings.map((heading) => ({ id: heading.id, text: heading.textContent ?? "" }));

    let frame = 0;
    // The current section is the last heading that has scrolled past a line just under the header.
    const spy = () => {
      frame = 0;
      const line = 120;
      active = headings.findLast((heading) => heading.getBoundingClientRect().top <= line)?.id ?? headings[0]?.id ?? "";
    };
    const onScroll = () => {
      frame ||= requestAnimationFrame(spy);
    };
    spy();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  });
</script>

<svelte:head><title>{doc.page ? `${doc.page.title} · ` : ""}Documentación · Tsunami</title></svelte:head>

{#snippet contents()}
  {#each DOC_SECTIONS as section (section.title)}
    <div class="group">
      <p class="t-mono-xs group-title">{section.title}</p>
      <ul>
        {#each section.pages as link (link.href)}
          <li><a href={link.href} class="t-label-md" aria-current={current(link.href)}>{link.title}</a></li>
        {/each}
      </ul>
    </div>
  {/each}
{/snippet}

<div class="docs gutter">
  <!-- A phone shows the guide as a closed list above the text; keyed by path so it closes after a link. -->
  {#key page.url.pathname}
    <details class="toc">
      <summary>
        <span class="t-mono-xs muted">Contenido</span>
        <span class="t-label-md">{doc.page?.title ?? "Documentación"}</span>
      </summary>
      <nav class="sidebar" aria-label="Documentación">{@render contents()}</nav>
    </details>
  {/key}
  <nav class="sidebar wide" aria-label="Documentación">{@render contents()}</nav>

  <article class="prose" bind:this={article}>
    {#if doc.page}
      <h1 class="t-h4">{doc.page.title}</h1>
    {/if}
    {@render children()}

    {#if doc.previous || doc.next}
      <nav class="pager" aria-label="Páginas">
        {#if doc.previous}
          <a href={doc.previous.href} class="turn">
            <span class="t-label-xs muted">Anterior</span>
            <span class="t-label-md title"><ArrowIcon class="back" />{doc.previous.title}</span>
          </a>
        {/if}
        {#if doc.next}
          <a href={doc.next.href} class="turn next">
            <span class="t-label-xs muted">Siguiente</span>
            <span class="t-label-md title">{doc.next.title}<ArrowIcon /></span>
          </a>
        {/if}
      </nav>
    {/if}
  </article>

  {#if sections.length > 1}
    <nav class="on-page" aria-label="En esta página">
      <p class="t-mono-xs group-title">En esta página</p>
      <ul>
        {#each sections as section (section.id)}
          <li>
            <a href={`#${section.id}`} class="t-body-sm" aria-current={active === section.id ? "location" : undefined}
              >{section.text}</a
            >
          </li>
        {/each}
      </ul>
    </nav>
  {/if}
</div>

<style>
  .docs {
    display: grid;
    gap: 32px;
    padding-top: 40px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .toc {
    border: 1px solid var(--border-faint);
    border-radius: 12px;
    background: var(--surface);
  }

  summary {
    display: flex;
    align-items: baseline;
    gap: 12px;
    padding: 12px 16px;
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

  .toc[open] summary::after {
    content: "−";
  }

  .toc .sidebar {
    padding: 4px 16px 16px;
    border-top: 1px solid var(--border-faint);
  }

  .sidebar {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .sidebar.wide {
    display: none;
  }

  .group-title {
    margin: 12px 0 6px;
    color: var(--ink-alpha-64);
    text-transform: uppercase;
  }

  ul {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .sidebar a {
    margin-left: -10px;
  }

  .turn :global(.back) {
    transform: scaleX(-1);
  }

  .sidebar a {
    display: block;
    padding: 6px 10px;
    border-radius: 8px;
    color: var(--ink-alpha-64);
    white-space: nowrap;
    transition:
      background-color 150ms var(--ease-disclosure),
      color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    .sidebar a:hover {
      color: var(--ink);
      background: var(--ink-alpha-4);
    }
  }

  .sidebar a[aria-current="page"] {
    color: var(--tide-ink);
    background: var(--tide-6);
  }

  .on-page {
    display: none;
  }

  @media (min-width: 900px) {
    .docs {
      grid-template-columns: 180px minmax(0, 1fr);
      gap: 48px;
      padding-top: 40px;
    }

    .toc {
      display: none;
    }

    .sidebar.wide,
    .on-page {
      position: sticky;
      top: calc(var(--header-height) + 24px);
      align-self: start;
      max-height: calc(100dvh - var(--header-height) - 48px);
      overflow-y: auto;
    }

    .sidebar.wide {
      display: flex;
      gap: 24px;
    }

    .group-title {
      margin-top: 0;
    }
  }

  /* The outline needs its own column; below this width the reading column would drop under 60 characters. */
  @media (min-width: 1200px) {
    .docs {
      grid-template-columns: 180px minmax(0, 1fr) 168px;
      gap: 40px;
    }

    .on-page {
      display: block;
    }
  }

  .on-page a {
    display: block;
    padding: 4px 0 4px 12px;
    border-left: 1px solid var(--border-faint);
    color: var(--ink-alpha-64);
    text-wrap: pretty;
    transition:
      border-color 150ms var(--ease-disclosure),
      color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    .on-page a:hover {
      color: var(--ink);
    }
  }

  .on-page a[aria-current="location"] {
    border-color: var(--tide-ink);
    color: var(--ink);
  }

  .prose {
    max-width: 68ch;
    min-width: 0;
  }

  .prose h1 {
    margin-bottom: 12px;
    text-wrap: balance;
  }

  .prose :global(.lead) {
    margin-bottom: 28px;
    color: var(--ink-alpha-64);
    font-size: 1.0625rem;
    line-height: 1.6;
  }

  .prose :global(h2) {
    margin: 40px 0 10px;
    font-size: 1.25rem;
    font-weight: 500;
    letter-spacing: -0.01em;
    text-wrap: balance;
    scroll-margin-top: calc(var(--header-height) + 24px);
  }

  .prose :global(h3) {
    margin: 28px 0 8px;
    font-size: 1.0625rem;
    font-weight: 500;
  }

  .prose :global(p),
  .prose :global(li) {
    line-height: 1.7;
  }

  .prose :global(p + p),
  .prose :global(p + ul),
  .prose :global(p + ol),
  .prose :global(ul + p),
  .prose :global(ol + p) {
    margin-top: 14px;
  }

  .prose :global(ul:not(.plain)),
  .prose :global(ol) {
    display: block;
    padding-left: 1.25em;
  }

  .prose :global(ul:not(.plain)) {
    list-style: disc;
  }

  .prose :global(ol) {
    list-style: decimal;
  }

  .prose :global(li + li) {
    margin-top: 6px;
  }

  /* :where keeps this rule weaker than a page's own scoped link styles. */
  .prose :global(a:where(:not(.turn))) {
    color: var(--tide-ink);
    text-decoration: underline;
    text-decoration-thickness: 1px;
    text-underline-offset: 3px;
  }

  .prose :global(strong) {
    font-weight: 500;
    color: var(--ink);
  }

  .prose :global(table) {
    width: 100%;
    margin: 20px 0;
    border-collapse: collapse;
    font-size: 0.9375rem;
  }

  .prose :global(th),
  .prose :global(td) {
    padding: 10px 12px 10px 0;
    border-bottom: 1px solid var(--border-faint);
    text-align: left;
    vertical-align: top;
  }

  .prose :global(th) {
    color: var(--ink-alpha-64);
    font-weight: 500;
  }

  .prose :global(code),
  .prose :global(pre) {
    font-family: var(--font-mono);
    font-size: 0.875em;
  }

  .prose :global(pre code) {
    font-size: inherit;
  }

  /* A long line scrolls inside its box, never over the outline beside it. */
  .prose :global(pre) {
    margin: 16px 0;
    padding: 14px 18px;
    overflow-x: auto;
    border: 1px solid var(--border-faint);
    border-radius: 10px;
    background: var(--ink-alpha-2);
    line-height: 1.8;
    white-space: pre;
  }

  .prose :global(.scroll) {
    margin: 20px 0;
    overflow-x: auto;
  }

  .prose :global(.scroll table) {
    margin: 0;
    min-width: 520px;
  }

  .prose :global(.num) {
    font-variant-numeric: tabular-nums;
  }

  /* A pipeline drawn as numbered boxes joined by a rule, from source to result. */
  .prose :global(ol.flow) {
    display: grid;
    gap: 0;
    margin: 24px 0;
    padding: 0;
    list-style: none;
    counter-reset: flow;
  }

  .prose :global(ol.flow > li) {
    position: relative;
    margin: 0;
    padding: 14px 16px 14px 52px;
    border: 1px solid var(--border-faint);
    border-radius: 10px;
    background: var(--surface);
    counter-increment: flow;
  }

  .prose :global(ol.flow > li + li) {
    margin-top: 20px;
  }

  .prose :global(ol.flow > li + li::after) {
    position: absolute;
    top: -21px;
    left: 27px;
    width: 1px;
    height: 20px;
    background: var(--tide-24);
    content: "";
  }

  .prose :global(ol.flow > li::before) {
    position: absolute;
    top: 14px;
    left: 16px;
    color: var(--tide-ink);
    font-family: var(--font-mono);
    font-size: 0.8125rem;
    content: counter(flow, decimal-leading-zero);
  }

  .prose :global(.note) {
    margin: 24px 0;
    padding: 16px 20px;
    border-left: 2px solid var(--tide-ink);
    border-radius: 0 10px 10px 0;
    background: var(--ink-alpha-4);
  }

  .pager {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 56px;
    padding-top: 24px;
    border-top: 1px solid var(--border-faint);
  }

  .turn {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 12px;
    transition: border-color 150ms var(--ease-disclosure);
  }

  @media (hover: hover) {
    .turn:hover {
      border-color: var(--control-border);
    }
  }

  .turn.next {
    grid-column: 2;
    text-align: right;
  }

  /* The arrow stays on the title's first line; a long title wraps beside it. */
  .title {
    display: flex;
    gap: 6px;
    align-items: flex-start;
  }

  .title :global(svg) {
    flex: none;
    width: 16px;
    height: 20px;
  }

  .next .title {
    justify-content: flex-end;
  }
</style>
