<script lang="ts">
  import { enhance } from "$app/forms";
  import { invalidateAll } from "$app/navigation";

  import PageHeader from "#lib/components/PageHeader.svelte";
  import SectionLabel from "#lib/components/SectionLabel.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Disclosure from "#lib/components/ui/Disclosure.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatSeconds, modelLabel, runTime, shortId } from "#lib/admin-overview.js";
  import { formatWhen } from "#lib/format.js";
  import { stepLabel } from "#lib/simulation-status.js";

  let { data, form } = $props();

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
  const remote = $derived(data.remote);

  function confirmRevoke(event: SubmitEvent, name: string) {
    if (!confirm(`¿Revocar a ${name}? Su próxima llamada será rechazada.`)) event.preventDefault();
  }
</script>

<svelte:head><title>Administración · Tsunami</title></svelte:head>

<PageHeader>
  {#snippet title()}Administración{/snippet}
  {#snippet description()}Trabajadores, cola y trabajos recientes de este despliegue.{/snippet}
</PageHeader>

<div class="page-content">
  <SectionLabel index={1} total={4} title="Cola" id="queue-title" />
  <section aria-labelledby="queue-title" class="gutter block">
    <dl class="stats">
      <div class="stat">
        <dt class="t-body-sm muted">En cola</dt>
        <dd class="t-h3 num">{queue.queued}</dd>
        {#if queue.oldest_queued_age_seconds !== null}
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

  <SectionLabel index={2} total={4} title="Trabajadores" id="workers-title" />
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
                {worker.online ? "En línea" : "Sin señal"}{worker.last_seen_at
                  ? ` · última señal ${when(worker.last_seen_at)}`
                  : ""}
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

  <SectionLabel index={3} total={4} title="Trabajos recientes" id="jobs-title" />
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

  <SectionLabel index={4} total={4} title="Trabajadores remotos" id="remote-title" />
  <section aria-labelledby="remote-title">
    <form method="POST" action="?/enroll" use:enhance class="gutter block enroll">
      <Field
        label="Institución"
        hint="Un código sirve para un trabajador y vence en 7 días."
        error={form?.enrollError}
      >
        {#snippet children(props)}
          <input
            {...props}
            name="institution"
            maxlength="80"
            autocomplete="organization"
            value={form?.institution ?? ""}
            class="control"
          />
        {/snippet}
      </Field>
      <Button type="submit" variant="secondary">Crear código</Button>
    </form>

    {#if form?.enrollment}
      <div class="gutter issued">
        <Alert title="Código para {form.enrollment.institution}">
          <p>Entrégalo al responsable del trabajador. Solo se muestra ahora; vence {when(form.enrollment.expires_at)}.</p>
          <p class="t-mono-sm code">{form.enrollment.code}</p>
        </Alert>
      </div>
    {/if}

    {#if form?.revokeError}
      <div class="gutter issued"><Alert tone="error">{form.revokeError}</Alert></div>
    {/if}

    {#if remote.workers.length === 0 && remote.open_enrollments.length === 0}
      <p class="t-body-md muted gutter block">Ninguna institución se ha unido todavía.</p>
    {:else}
      <ul>
        {#each remote.workers as worker (worker.worker_id)}
          <li class="row gutter">
            <div class="main">
              <p class="t-label-lg ellipsis">{worker.name}</p>
              <p class="t-body-sm muted ellipsis">
                {worker.institution} · se unió {when(worker.created_at)}{worker.last_seen_at
                  ? ` · última señal ${when(worker.last_seen_at)}`
                  : ""}
              </p>
            </div>
            <div class="side">
              {#if worker.revoked_at}
                <p class="t-body-sm danger">Revocado {when(worker.revoked_at)}</p>
              {:else}
                <form
                  method="POST"
                  action="?/revoke"
                  use:enhance
                  onsubmit={(event) => confirmRevoke(event, worker.name)}
                >
                  <input type="hidden" name="worker_id" value={worker.worker_id} />
                  <Button type="submit" variant="tertiary">Revocar</Button>
                </form>
              {/if}
            </div>
          </li>
        {/each}
        {#each remote.open_enrollments as code (code.id)}
          <li class="row gutter">
            <div class="main">
              <p class="t-label-lg ellipsis">{code.institution}</p>
              <p class="t-body-sm muted">Código sin usar · creado {when(code.created_at)}</p>
            </div>
            <div class="side">
              <p class="t-body-sm muted">Vence {when(code.expires_at)}</p>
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

  .enroll {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: 12px 16px;
  }

  .enroll > :global(.field) {
    flex: 1 1 240px;
  }

  .enroll > :global(.button) {
    margin-top: 26px;
  }

  .issued {
    padding-bottom: 24px;
  }

  .code {
    margin-top: 8px;
    user-select: all;
    word-break: break-all;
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
