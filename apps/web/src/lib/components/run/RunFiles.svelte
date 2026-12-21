<script lang="ts">
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import { formatDate } from "#lib/format.js";
  import { runFiles } from "#lib/run-outputs.js";

  interface Props {
    /** The run's outputs route. */
    base: string;
    outputs: string[];
    /** When the files were deleted, or null while they exist. */
    expiredAt: Date | null;
  }

  let { base, outputs, expiredAt }: Props = $props();

  const files = $derived(runFiles(outputs));
</script>

{#if expiredAt}
  <p class="t-body-md muted">
    Los archivos de esta simulación se eliminaron el
    {formatDate(expiredAt)}. Los parámetros y los tiempos de arribo se conservan.
  </p>
{:else if outputs.length === 0}
  <p class="t-body-md muted">La simulación terminó, pero no dejó archivos.</p>
{:else}
  <ul class="files">
    {#each files.main as file (file.name)}
      <li>
        <a href="{base}/{file.name}" class="file">
          <span class="t-label-lg">{file.label}</span>
          <span class="kind t-mono-xs">{file.kind}</span>
          <ArrowIcon class="download" />
        </a>
      </li>
    {/each}
  </ul>
  {#if files.other.length > 0}
    <div>
      <Disclosure summary="Otros archivos ({files.other.length})" variant="inset">
        <ul>
          {#each files.other as file (file.name)}
            <li>
              <a href="{base}/{file.name}" class="other t-body-md">
                {file.label}
                <span class="kind t-mono-xs">{file.kind}</span>
              </a>
            </li>
          {/each}
        </ul>
      </Disclosure>
    </div>
  {/if}
{/if}

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .files li + li {
    border-top: 1px solid var(--border-faint);
  }

  .files {
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .file {
    display: flex;
    min-height: 52px;
    align-items: center;
    gap: 12px;
    padding: 10px 14px;
    transition: background-color 0.15s;
  }

  .file:hover {
    background: var(--ink-alpha-2);
  }

  .file :global(.download) {
    flex-shrink: 0;
    color: var(--ink-alpha-48);
    rotate: 90deg;
    transition:
      transform 0.2s,
      color 0.2s;
  }

  .file:hover :global(.download) {
    color: var(--ink);
    transform: translateX(2px);
  }

  .file .t-label-lg {
    flex: 1;
  }

  .kind {
    color: var(--ink-alpha-64);
  }

  .other {
    display: flex;
    min-height: 44px;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    transition: color 0.2s;
  }

  .other:hover {
    color: var(--tide-ink);
  }
</style>
