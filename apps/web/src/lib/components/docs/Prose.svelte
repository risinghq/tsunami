<script lang="ts">
  import type { Snippet } from "svelte";

  let { children }: { children: Snippet } = $props();
</script>

<!-- The look of a guide page's own markup: a page writes plain headings, paragraphs and tables. -->
<div class="prose">{@render children()}</div>

<style>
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

  .prose :global(dl + p) {
    margin-top: 28px;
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
  .prose :global(a:where(:not(.button))) {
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

  /* A path longer than the screen breaks inside the line. */
  .prose :global(code) {
    overflow-wrap: anywhere;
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
  }

  .prose :global(.num) {
    font-variant-numeric: tabular-nums;
  }

  /* A figure keeps its unit on the same line; a table too wide for the screen then scrolls. */
  .prose :global(td.num),
  .prose :global(tbody.num td) {
    white-space: nowrap;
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
</style>
