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
  const online = $derived(overview.workers.filter((worker) => worker.online).length);

  // The overview is a snapshot; refresh it while the tab is open.
  $effect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void invalidateAll();
    }, 15_000);
    return () => clearInterval(timer);
  });

  const when = (iso: string) => formatWhen(new Date(iso), now);

  type Worker = (typeof overview.workers)[number];

  function presence(worker: Worker): string {
    if (worker.revoked_at) return `Sin acceso desde ${when(worker.revoked_at)}`;
    if (worker.online) return "En línea";
    if (worker.last_seen_at) return `Última señal ${when(worker.last_seen_at)}`;
    return "Aún no se conecta";
  }

  function confirmRevoke(event: SubmitEvent, name: string) {
    const question = `¿Quitar el acceso a ${name}? Dejará de recibir simulaciones y necesitará un código nuevo para volver.`;
    if (!confirm(question)) event.preventDefault();
  }

  let copied = $state(false);

  async function copyCode(code: string) {
    await navigator.clipboard.writeText(code);
    copied = true;
    setTimeout(() => (copied = false), 2000);
  }
</script>

<svelte:head><title>Administración · Tsunami</title></svelte:head>

<PageHeader>
  {#snippet title()}Administración{/snippet}
  {#snippet description()}Qué simulaciones esperan, qué equipos las calculan y cómo terminaron las últimas.{/snippet}
</PageHeader>

<div class="page-content">
  <SectionLabel index={1} total={3} title="Simulaciones" id="queue-title" />
  <section aria-labelledby="queue-title" class="gutter block">
    {#if online === 0}
      <div class="health">
        <Alert tone={queue.queued > 0 ? "error" : "warning"} title="Ningún equipo está en línea">
          {#if queue.queued > 0}
            {queue.queued === 1 ? "Una simulación espera" : `${queue.queued} simulaciones esperan`} hasta que un equipo se
            conecte.
          {:else}
            Las simulaciones nuevas esperarán en cola hasta que un equipo se conecte.
          {/if}
        </Alert>
      </div>
    {/if}
    <dl class="stats">
      <div class="stat">
        <dt class="t-body-sm muted">En cola</dt>
        <dd class="t-h3 num">{queue.queued}</dd>
        {#if queue.oldest_queued_age_seconds !== null}
          <dd class="t-body-sm muted">La primera espera {formatSeconds(queue.oldest_queued_age_seconds)}</dd>
        {/if}
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">En curso</dt>
        <dd class="t-h3 num">{queue.running}</dd>
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">Completadas en 24 h</dt>
        <dd class="t-h3 num">{queue.completed_last_day}</dd>
      </div>
      <div class="stat">
        <dt class="t-body-sm muted">Fallidas en 24 h</dt>
        <dd class="t-h3 num" class:danger={queue.failed_last_day > 0}>{queue.failed_last_day}</dd>
      </div>
    </dl>
  </section>

  <SectionLabel index={2} total={3} title="Equipos de cálculo" id="workers-title" />
  <section aria-labelledby="workers-title">
    {#if form?.revokeError}
      <div class="gutter notice"><Alert tone="error">{form.revokeError}</Alert></div>
    {/if}

    {#if overview.workers.length === 0 && overview.open_enrollments.length === 0}
      <p class="t-body-md muted gutter block">
        Aún no hay equipos conectados. Cree un código abajo para conectar el primero.
      </p>
    {:else}
      <ul>
        {#each overview.workers as worker (worker.worker_id)}
          <li class="row gutter" class:revoked={worker.revoked_at}>
            <div class="main">
              <p class="t-label-lg ellipsis">{worker.name}</p>
              <p class="t-body-sm muted ellipsis">
                <span class="dot" class:online={worker.online} aria-hidden="true"></span>{presence(worker)} · {worker.institution}
              </p>
              {#each worker.jobs as job (job.simulation_id)}
                <p class="t-body-sm">
                  Calcula {modelLabel(job.model)}: {stepLabel(job.step ?? null).toLowerCase()}
                  <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
                </p>
              {:else}
                {#if worker.online}<p class="t-body-sm">Disponible</p>{/if}
              {/each}
            </div>
            {#if !worker.revoked_at}
              <div class="side">
                <form
                  method="POST"
                  action="?/revoke"
                  use:enhance
                  onsubmit={(event) => confirmRevoke(event, worker.name)}
                >
                  <input type="hidden" name="worker_id" value={worker.worker_id} />
                  <Button type="submit" variant="tertiary">Quitar acceso</Button>
                </form>
              </div>
            {/if}
          </li>
        {/each}
        {#each overview.open_enrollments as code (code.id)}
          <li class="row gutter">
            <div class="main">
              <p class="t-label-lg ellipsis">{code.institution}</p>
              <p class="t-body-sm muted">
                Código sin usar · creado {when(code.created_at)} · vence {when(code.expires_at)}
              </p>
            </div>
          </li>
        {/each}
      </ul>
    {/if}

    <form method="POST" action="?/enroll" use:enhance class="gutter block enroll">
      <Field
        label="Conectar otro equipo"
        hint="Escriba la institución que lo administra. Recibirá un código de un solo uso que vence en 7 días."
        error={form?.enrollError}
      >
        {#snippet children(props)}
          <input
            {...props}
            name="institution"
            maxlength="80"
            autocomplete="organization"
            placeholder="Institución"
            value={form?.institution ?? ""}
            class="control"
          />
        {/snippet}
      </Field>
      <Button type="submit" variant="secondary">Crear código</Button>
    </form>

    {#if form?.enrollment}
      <div class="gutter notice">
        <Alert title="Código para {form.enrollment.institution}">
          <p>Entréguelo a quien administra el equipo. Solo se muestra esta vez y vence {when(form.enrollment.expires_at)}.</p>
          <div class="code-row">
            <p class="t-mono-sm code">{form.enrollment.code}</p>
            <Button type="button" variant="tertiary" onclick={() => copyCode(form.enrollment.code)}>
              <span class="swap" aria-live="polite">
                <span class:hidden={copied}>Copiar</span>
                <span class:hidden={!copied}>Copiado</span>
              </span>
            </Button>
          </div>
        </Alert>
      </div>
    {/if}
  </section>

  <SectionLabel index={3} total={3} title="Últimas simulaciones" id="jobs-title" />
  <section aria-labelledby="jobs-title">
    {#if overview.recent_jobs.length === 0}
      <p class="t-body-md muted gutter block">Aún no se ha corrido ninguna simulación.</p>
    {:else}
      <ul>
        {#each overview.recent_jobs as job (job.simulation_id)}
          {@const ran = runTime(job.started_at, job.finished_at, now)}
          {@const detail = [
            job.status === "running" ? stepLabel(job.step ?? null) : null,
            job.worker_name ? `en ${job.worker_name}` : null,
          ]
            .filter(Boolean)
            .join(" ")}
          <li class="row gutter">
            <div class="main">
              <p class="t-label-lg">
                {modelLabel(job.model)}
                <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
              </p>
              {#if detail}<p class="t-body-sm muted ellipsis">{detail}</p>{/if}
              {#if job.error}
                <Disclosure summary="Ver el error" variant="inset">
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

  .health {
    margin-bottom: 24px;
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

  li + li,
  ul + .enroll {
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

  .revoked .main {
    opacity: 0.64;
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
    margin-right: 6px;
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
    flex: 1 1 320px;
  }

  .enroll > :global(.button) {
    margin-top: 26px;
  }

  .notice {
    padding-bottom: 24px;
  }

  .notice:first-child {
    padding-top: 24px;
  }

  .code-row {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 8px;
  }

  .code {
    min-width: 0;
    flex: 1;
    user-select: all;
    word-break: break-all;
  }

  .swap {
    display: inline-grid;
  }

  .swap > span {
    grid-area: 1 / 1;
  }

  .hidden {
    visibility: hidden;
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
