<script lang="ts">
  import { invalidateAll } from "$app/navigation";

  import JobHistory from "#lib/components/admin/JobHistory.svelte";
  import Pane from "#lib/components/admin/Pane.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { modelLabel, runTime, shortId } from "#lib/admin-overview.js";
  import { formatCoordinates, formatMagnitude } from "#lib/format.js";
  import { formatLogTime } from "#lib/run-history.js";
  import { isInFlight } from "#lib/simulation-status.js";

  let { data } = $props();

  const run = $derived(data.report.run);
  const now = $derived(data.loadedAt);
  const inFlight = $derived(isInFlight(run.status));

  const JOB_TITLE = { wave: "Propagación de la ola", flood: "Inundación de la costa" };

  $effect(() => {
    if (!inFlight) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void invalidateAll();
    }, 15_000);
    return () => clearInterval(timer);
  });
</script>

<svelte:head><title>Historial {shortId(run.id)} · Tsunami</title></svelte:head>

<PageHeader compact back={{ href: "/admin", label: "Administración" }}>
  {#snippet title()}{modelLabel(run.model)} {shortId(run.id)}{/snippet}
  {#snippet actions()}<Status status={run.status} />{/snippet}
</PageHeader>

<div class="page-content">
  <dl class="facts gutter">
    <div>
      <dt class="t-body-sm muted">Sismo</dt>
      <dd class="t-body-md num">
        M {formatMagnitude(run.params.Mw)} · {run.params.h} km · {formatCoordinates(run.params.lat0, run.params.lon0)}
      </dd>
    </div>
    <div>
      <dt class="t-body-sm muted">Pedida (hora de Perú)</dt>
      <dd class="t-body-md num">{formatLogTime(new Date(run.created_at))}</dd>
    </div>
    <div>
      <dt class="t-body-sm muted">Cálculo</dt>
      <dd class="t-body-md num">{runTime(run.started_at, run.finished_at, now) ?? "aún no empieza"}</dd>
    </div>
    <div>
      <dt class="t-body-sm muted">Identificador</dt>
      <dd class="t-mono-xs id">{run.id}</dd>
    </div>
  </dl>

  {#if run.error}
    <div class="gutter notice"><Alert tone="error" title="Error de la simulación">{run.error}</Alert></div>
  {/if}

  {#each data.report.jobs as job (job.id)}
    <div class="job">
      <Pane id="job-{job.kind}" title={JOB_TITLE[job.kind]}>
        {#snippet actions()}<Status status={job.status} />{/snippet}
        {#if job.events.length > 0}
          <JobHistory events={job.events} {now} />
        {:else}
          <p class="t-body-md muted gutter empty">
            {job.status === "queued" ? "Ningún equipo la ha tomado todavía." : "No se guardó el historial de esta parte."}
          </p>
        {/if}
        <div class="gutter input">
          <Disclosure summary="Ver la entrada que recibe el equipo" variant="inset">
            <pre class="t-mono-xs code">{JSON.stringify(job.input, null, 2)}</pre>
          </Disclosure>
        </div>
      </Pane>
    </div>
  {/each}
</div>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .facts {
    display: grid;
    gap: 12px 16px;
    padding-block: 16px;
  }

  .id {
    overflow-wrap: anywhere;
  }

  .notice {
    padding-bottom: 16px;
  }

  .job {
    border-top: 1px solid var(--border-faint);
  }

  .empty {
    padding-block: 24px;
  }

  .input {
    padding-bottom: 16px;
  }

  .code {
    overflow-x: auto;
  }

  @media (min-width: 768px) {
    .facts {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
