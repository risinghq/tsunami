<script lang="ts">
  import type { RunFile } from "#lib/run-outputs.js";

  /** Download links for the files a reader seldom needs, each named by what it holds. */
  interface Props {
    /** The route that serves the files. */
    base: string;
    files: readonly RunFile[];
  }

  let { base, files }: Props = $props();
</script>

<ul>
  {#each files as file (file.name)}
    <li>
      <a href="{base}/{file.name}" class="t-body-md" download>
        {file.label}
        <span class="kind t-mono-xs">{file.kind}</span>
      </a>
    </li>
  {/each}
</ul>

<style>
  a {
    display: flex;
    min-height: 44px;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    transition: color 0.2s;
  }

  a:hover {
    color: var(--tide-ink);
  }

  .kind {
    color: var(--ink-alpha-64);
  }
</style>
