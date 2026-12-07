<script lang="ts">
  import { invalidateAll } from "$app/navigation";

  import PageHeader from "#lib/components/PageHeader.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatSeconds, modelLabel, runTime, shortId } from "#lib/admin-overview.js";
  import { formatWhen } from "#lib/format.js";
  import { stepLabel } from "#lib/simulation-status.js";

  let { data } = $props();

  const overview = $derived(data.overview);
  const queue = $derived(overview.queue);
  const now = $derived(data.loadedAt);

  // The overview is a snapshot; refresh it while the tab is open.
  $effect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void invalidateAll();
    }, 15_000);
    return () => clearInterval(timer);
  });

  const when = (iso: string) => formatWhen(new Date(iso), now);
</script>

<svelte:head><title>Administración · TSDHN</title></svelte:head>

<PageHeader>
  {#snippet title()}Administración{/snippet}
  {#snippet description()}Trabajadores, cola y trabajos recientes de este despliegue.{/snippet}
</PageHeader>

<div class="page-content">
  <SectionLabel index={1} total={3} title="Cola" id="queue-title" />
  <section aria-labelledby="queue-title" class="gutter block">
    <dl class="stats">
      <div class="stat">
        <dt class="t-body-sm muted">En cola</dt>
        <dd class="t-h3 num">{queue.queued}</dd>
        {#if queue.queued > 0}
          <dd class="t-body-sm muted">El más antiguo espera {formatSeconds(queue.oldest_queued_age_seconds)}</dd>
        {/if}
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">En curso</dt>
        <dd class="t-h3 num">{queue.running}</dd>
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">Listos en 24 h</dt>
        <dd class="t-h3 num">{queue.completed_last_day}</dd>
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">Fallidos en 24 h</dt>
        <dd class="t-h3 num" class:danger={queue.failed_last_day > 0}>{queue.failed_last_day}</dd>
      </div>
    </dl>
  </section>

  <SectionLabel index={2} total={3} title="Trabajadores" id="workers-title" />
  <section aria-labelledby="workers-title">
    {#if overview.workers.length === 0}
      <p class="t-body-md muted gutter block">
        Ningún trabajador dio señal en el último día. Los trabajos esperan en cola hasta que uno se conecte.
      </p>
    {:else}
      <ul>
        {#each overview.workers as worker (worker.worker_id)}
          <li class="row gutter">
            <div class="main">
              <p class="t-mono-sm ellipsis" title={worker.worker_id}>{worker.worker_id}</p>
              <p class="t-body-sm muted">
                <span class="dot" class:online={worker.online} aria-hidden="true"></span>
                {worker.online ? "En línea" : "Sin señal"} · última señal {when(worker.last_seen_at)}
              </p>
            </div>
            <div class="side">
              {#each worker.jobs as job (job.simulation_id)}
                <p class="t-body-sm">
                  {modelLabel(job.model)} · {stepLabel(job.step ?? null)}
                  <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
                </p>
              {:else}
                <p class="t-body-sm muted">Libre</p>
              {/each}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  <SectionLabel index={3} total={3} title="Trabajos recientes" id="jobs-title" />
  <section aria-labelledby="jobs-title">
    {#if overview.recent_jobs.length === 0}
      <p class="t-body-md muted gutter block">Aún no hay trabajos.</p>
    {:else}
      <ul>
        {#each overview.recent_jobs as job (job.simulation_id)}
          {@const ran = runTime(job.started_at, job.finished_at, now)}
          {@const detail = [job.status === "running" ? stepLabel(job.step ?? null) : null, job.worker_id]
            .filter(Boolean)
            .join(" · ")}
          <li class="row gutter">
            <div class="main">
              <p class="t-label-lg">
                {modelLabel(job.model)}
                <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
              </p>
              {#if detail}<p class="t-body-sm muted ellipsis">{detail}</p>{/if}
              {#if job.error}
                <Disclosure summary="Error" variant="inset">
                  <pre class="t-mono-xs trace">{job.error}</pre>
                </Disclosure>
              {/if}
            </div>
            <div class="side">
              <Status status={job.status} />
              <p class="t-body-sm muted num">
                <time datetime={job.created_at} title={new Date(job.created_at).toLocaleString("es-PE")}>
                  {when(job.created_at)}
                </time>{ran === null ? "" : ` · ${ran}`}
              </p>
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
</div>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .block {
    padding-block: 32px;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 24px 16px;
  }

  .stat {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .danger {
    color: var(--danger);
  }

  li + li {
    border-top: 1px solid var(--border-faint);
  }

  .row {
    display: flex;
    align-items: flex-start;
    gap: 16px;
    padding-block: 16px;
  }

  .main {
    display: flex;
    min-width: 0;
    flex: 1;
    flex-direction: column;
    gap: 2px;
  }

  .side {
    display: flex;
    flex-shrink: 0;
    flex-direction: column;
    align-items: flex-end;
    gap: 2px;
    text-align: right;
  }

  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 4px;
    border-radius: 50%;
    background: var(--ink-alpha-48);
  }

  .dot.online {
    background: var(--ok);
  }

  .trace {
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
  }

  @media (max-width: 639px) {
    .row {
      flex-direction: column;
      gap: 8px;
    }

    .side {
      align-items: flex-start;
      text-align: left;
    }
  }

  @media (min-width: 768px) {
    .stats {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }
</style>
