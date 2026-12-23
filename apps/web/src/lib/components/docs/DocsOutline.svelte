<script lang="ts">
  import { page } from "$app/state";

  import { headingId } from "#lib/docs.js";

  let { article }: { article: HTMLElement | undefined } = $props();

  let sections: { id: string; text: string; nested: boolean }[] = $state([]);
  let active = $state("");

  // The outline reads the rendered page's headings, so a page only writes them. It reruns on each navigation.
  $effect(() => {
    void page.url.pathname;
    if (!article) return;
    const headings = [...article.querySelectorAll("h2, h3")];
    for (const heading of headings) heading.id ||= headingId(heading.textContent ?? "");
    sections = headings.map((heading) => ({
      id: heading.id,
      text: heading.textContent ?? "",
      nested: heading.tagName === "H3",
    }));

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

{#if sections.length > 1}
  <nav aria-label="En esta página">
    <p class="t-label-md">En esta página</p>
    <ul>
      {#each sections as section (section.id)}
        <li>
          <a
            href={`#${section.id}`}
            class="t-body-sm"
            class:nested={section.nested}
            aria-current={active === section.id ? "location" : undefined}>{section.text}</a
          >
        </li>
      {/each}
    </ul>
  </nav>
{/if}

<style>
  p {
    margin-bottom: 8px;
  }

  a {
    display: block;
    border-left: 1px solid var(--border-faint);
    padding: 5px 0 5px 12px;
    color: var(--ink-alpha-64);
    text-wrap: pretty;
    transition:
      border-color 150ms var(--ease-disclosure),
      color 150ms var(--ease-disclosure);
  }

  .nested {
    padding-left: 26px;
  }

  @media (hover: hover) {
    a:hover {
      color: var(--ink);
    }
  }

  a[aria-current="location"] {
    border-color: var(--tide-ink);
    color: var(--ink);
  }
</style>
