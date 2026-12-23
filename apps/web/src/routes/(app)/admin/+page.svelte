<script lang="ts">
  import { enhance } from "$app/forms";
  import { invalidateAll } from "$app/navigation";

  import EnrollDialog from "#lib/components/admin/EnrollDialog.svelte";
  import Pane from "#lib/components/admin/Pane.svelte";
  import RecentRuns from "#lib/components/admin/RecentRuns.svelte";
  import WorkerList from "#lib/components/admin/WorkerList.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import StatusDot from "#lib/components/ui/StatusDot.svelte";
  import { formatSeconds } from "#lib/admin-overview.js";

  let { data, form } = $props();

  const overview = $derived(data.overview);
  const queue = $derived(overview.queue);
  const now = $derived(data.loadedAt);
  const active = $derived(overview.workers.filter((worker) => !worker.revoked_at));
  const online = $derived(active.filter((worker) => worker.online).length);

  const newest = $derived(overview.newest_release);
  const outdated = $derived(
    active.filter((worker) => worker.revision !== null && worker.revision !== newest).length,
  );

  let enroll = $state<EnrollDialog>();
  let retireForm = $state<HTMLFormElement>();

  function retireOlder() {
    const question =
      "¿Retirar las versiones anteriores? Los equipos que las usan dejarán de recibir simulaciones hasta que se actualicen.";
    if (confirm(question)) retireForm?.requestSubmit();
  }

  // The overview is a snapshot; refresh it while the tab is open.
  $effect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void invalidateAll();
    }, 15_000);
    return () => clearInterval(timer);
  });
</script>

<svelte:head><title>Administración · Tsunami</title></svelte:head>

<PageHeader compact>
  {#snippet title()}Administración{/snippet}
  {#snippet actions()}
    <p class="t-body-sm health" class:down={online === 0}>
      <StatusDot tone={online > 0 ? "online" : "down"} />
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
      <dt class="t-body-sm muted">Completadas en 24&nbsp;h</dt>
      <dd class="t-label-lg num">{queue.completed_last_day}</dd>
    </div>
    <div class="count">
      <dt class="t-body-sm muted">Fallidas en 24&nbsp;h</dt>
      <dd class="t-label-lg num" class:danger={queue.failed_last_day > 0}>{queue.failed_last_day}</dd>
    </div>
  </dl>

  <div class="columns">
    <Pane id="workers-title" title="Equipos de cálculo">
      {#snippet actions()}
        <Button type="button" variant="secondary" onclick={() => enroll?.open()}>Conectar equipo</Button>
      {/snippet}
      {#if form?.workerError}
        <div class="gutter notice"><Alert tone="error">{form.workerError}</Alert></div>
      {/if}
      {#if newest && outdated > 0}
        <div class="gutter notice release">
          <Alert tone="warning">
            {outdated === 1 ? "Un equipo usa" : `${outdated} equipos usan`} una versión anterior a la más reciente
            (<span class="t-mono-xs">{newest.slice(0, 7)}</span>). Si esas versiones calculan mal, retírelas.
          </Alert>
          <form bind:this={retireForm} method="POST" action="?/retireOlder" use:enhance hidden></form>
          <Button type="button" variant="secondary" onclick={retireOlder}>Retirar versiones anteriores</Button>
        </div>
      {:else if form?.retiredReleases !== undefined}
        <div class="gutter notice">
          <Alert>Los equipos solo reciben simulaciones con la versión más reciente.</Alert>
        </div>
      {/if}
      <WorkerList workers={overview.workers} enrollments={overview.open_enrollments} {now} />
    </Pane>

    <Pane id="jobs-title" title="Últimas simulaciones">
      <RecentRuns runs={overview.recent_jobs} {now} />
    </Pane>
  </div>
</div>

<EnrollDialog
  bind:this={enroll}
  origin={data.origin}
  {now}
  institution={form?.institution}
  error={form?.enrollError}
/>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .danger {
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

  .notice {
    padding-top: 16px;
  }

  .release {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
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

  @media (min-width: 768px) {
    .counts {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }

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
  }
</style>
