<script lang="ts">
  import Row from "#lib/components/admin/Row.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { modelLabel, runDetail, shortId } from "#lib/admin-overview.js";
  import { formatWhen } from "#lib/format.js";
  import type { AdminOverview } from "#lib/server/jobs/overview.js";

  let { runs, now }: { runs: AdminOverview["recent_jobs"]; now: Date } = $props();
</script>

{#if runs.length === 0}
  <p class="t-body-md muted gutter empty">Aún no se ha corrido ninguna simulación.</p>
{:else}
  <ul>
    {#each runs as run (run.simulation_id)}
      {@const detail = runDetail(run, now)}
      <Row>
        <p class="t-label-lg ellipsis">
          {run.check_of ? "Comprobación de" : ""}
          {modelLabel(run.model)}
          <a class="t-mono-xs id" href="/admin/runs/{run.simulation_id}" title="Ver el historial">
            {shortId(run.simulation_id)}
          </a>
        </p>
        {#if run.check_of}
          <p class="t-body-sm muted">
            Repite <span class="t-mono-xs" title={run.check_of}>{shortId(run.check_of)}</span> en un equipo
            propio
          </p>
        {/if}
        {#if detail}<p class="t-body-sm muted">{detail}</p>{/if}
        {#if run.error}
          <Disclosure summary="Ver el error" variant="inset">
            <pre class="t-mono-xs trace">{run.error}</pre>
          </Disclosure>
        {/if}

        {#snippet side()}
          <div class="side">
            <Status status={run.status} />
            <time
              class="t-body-sm muted num"
              datetime={run.created_at}
              title={new Date(run.created_at).toLocaleString("es-PE")}
            >
              {formatWhen(new Date(run.created_at), now)}
            </time>
          </div>
        {/snippet}
      </Row>
    {/each}
  </ul>
{/if}

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .id {
    padding-block: 12px;
    color: var(--ink-alpha-64);
    text-decoration: underline;
    text-underline-offset: 3px;
  }

  .id:hover {
    color: var(--ink);
  }

  .empty {
    padding-block: 24px;
  }

  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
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
    white-space: pre-wrap;
    word-break: break-word;
  }
</style>
