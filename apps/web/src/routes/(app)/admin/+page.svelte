<script lang="ts">
  import { enhance } from "$app/forms";
  import { invalidateAll } from "$app/navigation";
  import { DropdownMenu } from "bits-ui";

  import PageHeader from "#lib/components/PageHeader.svelte";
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
  const active = $derived(overview.workers.filter((worker) => !worker.revoked_at));
  const online = $derived(active.filter((worker) => worker.online).length);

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

  function revoke(worker: Worker) {
    const question = `¿Quitar el acceso a ${worker.name}? Dejará de recibir simulaciones y necesitará un código nuevo para volver.`;
    if (!confirm(question)) return;
    (document.getElementById(`revoke-${worker.worker_id}`) as HTMLFormElement).requestSubmit();
  }

  let dialog = $state<HTMLDialogElement>();
  // The code is shown once, in the dialog that created it, and is gone when the dialog closes.
  let issued = $state<{ institution: string; code: string; expires_at: string } | null>(null);
  let copied = $state(false);

  async function copyCode(code: string) {
    await navigator.clipboard.writeText(code);
    copied = true;
    setTimeout(() => (copied = false), 2000);
  }
</script>

<svelte:head><title>Administración · Tsunami</title></svelte:head>

<PageHeader compact>
  {#snippet title()}Administración{/snippet}
  {#snippet actions()}
    <p class="t-body-sm health" class:down={online === 0}>
      <span class="dot" class:online={online > 0} aria-hidden="true"></span>
      {#if online === 0}
        Ningún equipo en línea
      {:else}
        {online} de {active.length} {active.length === 1 ? "equipo" : "equipos"} en línea
      {/if}
    </p>
  {/snippet}
</PageHeader>

<div class="page-content dashboard">
  {#if online === 0}
    <div class="gutter notice">
      <Alert tone={queue.queued > 0 ? "error" : "warning"}>
        {#if queue.queued > 0}
          {queue.queued === 1 ? "Una simulación espera" : `${queue.queued} simulaciones esperan`} hasta que un equipo se conecte.
        {:else}
          Las simulaciones nuevas esperarán en cola hasta que un equipo se conecte.
        {/if}
      </Alert>
    </div>
  {/if}

  <dl class="counts gutter">
    <div class="count">
      <dt class="t-body-sm muted">En cola</dt>
      <dd class="t-label-lg num">{queue.queued}</dd>
      {#if queue.oldest_queued_age_seconds !== null}
        <dd class="t-body-sm muted">la primera espera {formatSeconds(queue.oldest_queued_age_seconds)}</dd>
      {/if}
    </div>
    <div class="count">
      <dt class="t-body-sm muted">En curso</dt>
      <dd class="t-label-lg num">{queue.running}</dd>
    </div>
    <div class="count">
      <dt class="t-body-sm muted">Completadas en 24 h</dt>
      <dd class="t-label-lg num">{queue.completed_last_day}</dd>
    </div>
    <div class="count">
      <dt class="t-body-sm muted">Fallidas en 24 h</dt>
      <dd class="t-label-lg num" class:danger={queue.failed_last_day > 0}>{queue.failed_last_day}</dd>
    </div>
  </dl>

  <div class="columns">
    <section aria-labelledby="workers-title" class="pane">
      <div class="pane-head gutter">
        <h2 id="workers-title" class="t-mono-xs heading">Equipos de cálculo</h2>
        <Button type="button" variant="secondary" onclick={() => dialog?.showModal()}>Conectar equipo</Button>
      </div>
      <div class="pane-body">
        {#if form?.revokeError}
          <div class="gutter notice"><Alert tone="error">{form.revokeError}</Alert></div>
        {/if}

        {#if overview.workers.length === 0 && overview.open_enrollments.length === 0}
          <p class="t-body-md muted gutter empty">
            Aún no hay equipos. Use «Conectar equipo» para crear el código del primero.
          </p>
        {:else}
          <ul>
            {#each overview.workers as worker (worker.worker_id)}
              <li class="row gutter" class:revoked={worker.revoked_at}>
                <div class="main">
                  <p class="t-label-lg ellipsis">{worker.name}</p>
                  <p class="t-body-sm muted">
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
                  <form id="revoke-{worker.worker_id}" method="POST" action="?/revoke" use:enhance hidden>
                    <input type="hidden" name="worker_id" value={worker.worker_id} />
                  </form>
                  <DropdownMenu.Root>
                    <DropdownMenu.Trigger class="more" aria-label="Opciones de {worker.name}">
                      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                        <circle cx="3" cy="8" r="1.5" /><circle cx="8" cy="8" r="1.5" /><circle cx="13" cy="8" r="1.5" />
                      </svg>
                    </DropdownMenu.Trigger>
                    <DropdownMenu.Portal>
                      <DropdownMenu.Content align="end" sideOffset={4} preventScroll={false} class="menu">
                        <DropdownMenu.Item onSelect={() => revoke(worker)} class="menu-item t-label-md danger">
                          Quitar acceso
                        </DropdownMenu.Item>
                      </DropdownMenu.Content>
                    </DropdownMenu.Portal>
                  </DropdownMenu.Root>
                {/if}
              </li>
            {/each}
            {#each overview.open_enrollments as code (code.id)}
              <li class="row gutter">
                <div class="main">
                  <p class="t-label-lg ellipsis">{code.institution}</p>
                  <p class="t-body-sm muted">Código sin usar · vence {when(code.expires_at)}</p>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </section>

    <section aria-labelledby="jobs-title" class="pane">
      <div class="pane-head gutter">
        <h2 id="jobs-title" class="t-mono-xs heading">Últimas simulaciones</h2>
      </div>
      <div class="pane-body">
        {#if overview.recent_jobs.length === 0}
          <p class="t-body-md muted gutter empty">Aún no se ha corrido ninguna simulación.</p>
        {:else}
          <ul>
            {#each overview.recent_jobs as job (job.simulation_id)}
              {@const ran = runTime(job.started_at, job.finished_at, now)}
              {@const detail = [
                job.status === "running" ? stepLabel(job.step ?? null) : null,
                job.worker_name ? `en ${job.worker_name}` : null,
                ran,
              ]
                .filter(Boolean)
                .join(" · ")}
              <li class="row gutter">
                <div class="main">
                  <p class="t-label-lg ellipsis">
                    {modelLabel(job.model)}
                    <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
                  </p>
                  {#if detail}<p class="t-body-sm muted">{detail}</p>{/if}
                  {#if job.error}
                    <Disclosure summary="Ver el error" variant="inset">
                      <pre class="t-mono-xs trace">{job.error}</pre>
                    </Disclosure>
                  {/if}
                </div>
                <div class="side">
                  <Status status={job.status} />
                  <time
                    class="t-body-sm muted num"
                    datetime={job.created_at}
                    title={new Date(job.created_at).toLocaleString("es-PE")}
                  >
                    {when(job.created_at)}
                  </time>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </section>
  </div>
</div>

<dialog
  bind:this={dialog}
  class="dialog"
  aria-labelledby="enroll-title"
  onclose={() => {
    issued = null;
    copied = false;
  }}
>
  <h2 id="enroll-title" class="t-label-lg">Conectar un equipo</h2>
  {#if issued}
    <p class="t-body-sm muted">
      Entregue este código a quien administra el equipo en {issued.institution}. Solo se muestra esta vez y vence
      {when(issued.expires_at)}.
    </p>
    <div class="code-row">
      <p class="t-mono-sm code">{issued.code}</p>
      <Button type="button" variant="secondary" onclick={() => issued && copyCode(issued.code)}>
        <span class="swap" aria-live="polite">
          <span class:hidden={copied}>Copiar</span>
          <span class:hidden={!copied}>Copiado</span>
        </span>
      </Button>
    </div>
    <div class="dialog-actions">
      <Button type="button" variant="tertiary" onclick={() => dialog?.close()}>Listo</Button>
    </div>
  {:else}
    <form
      method="POST"
      action="?/enroll"
      use:enhance={() =>
        async ({ result, update }) => {
          await update({ reset: false });
          if (result.type === "success" && result.data?.enrollment) {
            issued = result.data.enrollment as typeof issued;
          }
        }}
      class="enroll"
    >
      <Field
        label="Institución"
        hint="Quien administra el equipo. Recibirá un código de un solo uso que vence en 7 días."
        error={form?.enrollError}
      >
        {#snippet children(props)}
          <!-- svelte-ignore a11y_autofocus -->
          <input
            {...props}
            name="institution"
            maxlength="80"
            autocomplete="organization"
            value={form?.institution ?? ""}
            class="control"
            autofocus
          />
        {/snippet}
      </Field>
      <div class="dialog-actions">
        <Button type="button" variant="tertiary" onclick={() => dialog?.close()}>Cancelar</Button>
        <Button type="submit">Crear código</Button>
      </div>
    </form>
  {/if}
</dialog>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .danger,
  :global(.menu-item.danger) {
    color: var(--danger);
  }

  .health {
    display: flex;
    align-items: center;
    color: var(--ink-alpha-64);
  }

  .health.down {
    color: var(--danger);
  }

  .dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    flex-shrink: 0;
    margin-right: 6px;
    border-radius: 50%;
    background: var(--ink-alpha-48);
  }

  .health.down .dot {
    background: var(--danger);
  }

  .dot.online {
    background: var(--ok);
  }

  .notice {
    padding-top: 16px;
  }

  .counts {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px 16px;
    padding-block: 16px;
    border-bottom: 1px solid var(--border-faint);
  }

  .count {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0 8px;
  }

  .count dt {
    flex-basis: 100%;
  }

  .count dd + dd {
    white-space: nowrap;
  }

  .pane-head {
    display: flex;
    min-height: 56px;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    border-bottom: 1px solid var(--border-faint);
  }

  .heading {
    color: var(--ink);
    text-transform: uppercase;
  }

  .empty {
    padding-block: 24px;
  }

  li + li {
    border-top: 1px solid var(--border-faint);
  }

  .row {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding-block: 12px;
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
  }

  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .row :global(.more) {
    display: inline-flex;
    width: 44px;
    height: 44px;
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    margin: -6px -10px 0 0;
    border-radius: 8px;
    color: var(--ink-alpha-64);
    fill: currentColor;
    transition: background-color 0.15s;
  }

  .row :global(.more:hover),
  .row :global(.more[data-state="open"]) {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }

  .trace {
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
  }

  .dialog {
    width: min(440px, calc(100vw - 32px));
    padding: 24px;
    margin: auto;
    border: 1px solid var(--border-faint);
    border-radius: 16px;
    background: var(--surface);
    box-shadow: var(--menu-shadow);
    color: var(--ink);
  }

  .dialog::backdrop {
    background: rgb(0 0 0 / 32%);
  }

  .dialog[open] {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .enroll {
    display: flex;
    flex-direction: column;
    gap: 16px;
    margin-top: 4px;
  }

  .dialog-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }

  .code-row {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .code {
    min-width: 0;
    flex: 1;
    padding: 10px 12px;
    border-radius: 8px;
    background: var(--ink-alpha-4);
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

  @media (min-width: 768px) {
    .counts {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }

  /* On a wide screen the two lists sit side by side, each scrolling inside the window. */
  @media (min-width: 996px) {
    .dashboard {
      display: flex;
      min-height: 0;
      flex: 1;
      flex-direction: column;
    }

    .columns {
      display: grid;
      min-height: 0;
      flex: 1;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    }

    .pane {
      display: flex;
      min-height: 0;
      flex-direction: column;
    }

    .pane + .pane {
      border-left: 1px solid var(--border-faint);
    }

    .pane-body {
      min-height: 0;
      flex: 1;
      overflow-y: auto;
      overscroll-behavior: contain;
    }
  }
</style>
