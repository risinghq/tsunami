<script lang="ts">
  import Row from "#lib/components/admin/Row.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import { formatLogTime, type HistoryEvent, historyOf } from "#lib/run-history.js";

  let { events, now }: { events: HistoryEvent[]; now: Date } = $props();
</script>

<ol>
  {#each historyOf(events, now) as entry (entry.id)}
    <Row>
      <p class="t-label-lg" class:danger={entry.tone === "danger"}>{entry.label}</p>
      {#if entry.detail}<p class="t-body-sm muted">{entry.detail}</p>{/if}

      {#snippet side()}
        <div class="side t-body-sm num">
          <time class="muted" datetime={entry.at.toISOString()}>{formatLogTime(entry.at)}</time>
          {#if entry.spent}<span>{entry.spent}</span>{/if}
        </div>
      {/snippet}

      {#snippet below()}
        {#if entry.error}<p class="t-mono-xs error">{entry.error}</p>{/if}
        {#if entry.traceback}
          <Disclosure summary="Ver la traza" variant="inset">
            <pre class="t-mono-xs trace">{entry.traceback}</pre>
          </Disclosure>
        {/if}
      {/snippet}
    </Row>
  {/each}
</ol>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .danger {
    color: var(--danger);
  }

  .error {
    overflow-wrap: anywhere;
  }

  .side {
    display: flex;
    flex-shrink: 0;
    flex-direction: column;
    align-items: flex-end;
    gap: 2px;
  }

  .trace {
    overflow-x: auto;
  }
</style>
