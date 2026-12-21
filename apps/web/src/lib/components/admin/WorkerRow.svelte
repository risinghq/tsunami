<script lang="ts">
  import { enhance } from "$app/forms";
  import { DropdownMenu } from "bits-ui";

  import Row from "#lib/components/admin/Row.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import StatusDot from "#lib/components/ui/StatusDot.svelte";
  import { modelLabel, shortId } from "#lib/admin-overview.js";
  import type { AdminOverview } from "#lib/server/jobs/overview.js";
  import { stepLabel } from "#lib/simulation-status.js";
  import { isPending, presence, presenceTone } from "#lib/worker-presence.js";

  let { worker, now }: { worker: AdminOverview["workers"][number]; now: Date } = $props();

  let revokeForm = $state<HTMLFormElement>();

  function revoke() {
    const question = `¿Quitar el acceso a ${worker.name}? Dejará de recibir simulaciones y necesitará un código nuevo para volver.`;
    if (confirm(question)) revokeForm?.requestSubmit();
  }
</script>

<Row dimmed={worker.revoked_at !== null}>
  <p class="t-label-lg ellipsis">{worker.name}</p>
  <p class="t-body-sm muted">
    <StatusDot tone={presenceTone(worker)} />{presence(worker, now)} · {worker.institution}
  </p>
  {#if worker.revision}
    <p class="t-body-sm muted">
      Versión <span class="t-mono-xs" title={worker.revision}>{worker.revision.slice(0, 7)}</span>
    </p>
  {/if}
  {#if worker.owner_email}
    <p class="t-body-sm muted ellipsis">Aportado por {worker.owner_email}</p>
  {/if}
  {#each worker.jobs as job (job.job_id)}
    <p class="t-body-sm">
      Calcula {modelLabel(job.model)}: {stepLabel(job.step ?? null).toLowerCase()}
      <span class="t-mono-xs muted" title={job.simulation_id}>{shortId(job.simulation_id)}</span>
    </p>
  {:else}
    {#if worker.online}<p class="t-body-sm">Disponible</p>{/if}
  {/each}

  {#snippet side()}
    {#if isPending(worker)}
      <form method="POST" action="?/approve" use:enhance class="approve">
        <input type="hidden" name="worker_id" value={worker.worker_id} />
        <Button type="submit" variant="secondary">Aprobar</Button>
      </form>
    {/if}
    {#if !worker.revoked_at}
      <form bind:this={revokeForm} method="POST" action="?/revoke" use:enhance hidden>
        <input type="hidden" name="worker_id" value={worker.worker_id} />
      </form>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger class="worker-more" aria-label="Opciones de {worker.name}">
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <circle cx="3" cy="8" r="1.5" /><circle cx="8" cy="8" r="1.5" /><circle cx="13" cy="8" r="1.5" />
          </svg>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} preventScroll={false} class="menu">
            <DropdownMenu.Item onSelect={revoke} class="menu-item t-label-md danger">Quitar acceso</DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    {/if}
  {/snippet}
</Row>

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .approve {
    flex-shrink: 0;
  }

  :global(.menu-item.danger) {
    color: var(--danger);
  }

  :global(.worker-more) {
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

  :global(.worker-more:hover),
  :global(.worker-more[data-state="open"]) {
    background: var(--ink-alpha-4);
    color: var(--ink);
  }
</style>
