<script lang="ts">
  import Row from "#lib/components/admin/Row.svelte";
  import WorkerRow from "#lib/components/admin/WorkerRow.svelte";
  import { formatWhen } from "#lib/format.js";
  import type { AdminOverview } from "#lib/server/jobs/overview.js";

  let {
    workers,
    enrollments,
    now,
  }: {
    workers: AdminOverview["workers"];
    enrollments: AdminOverview["open_enrollments"];
    now: Date;
  } = $props();
</script>

{#if workers.length === 0 && enrollments.length === 0}
  <p class="t-body-md muted gutter empty">
    Aún no hay equipos. Use «Conectar equipo» para crear el comando del primero, o comparta la página
    <a href="/machines">Aportar un equipo</a> con quien quiera aportar uno.
  </p>
{:else}
  <ul>
    {#each workers as worker (worker.worker_id)}
      <WorkerRow {worker} {now} />
    {/each}
    {#each enrollments as code (code.id)}
      <Row>
        <p class="t-label-lg ellipsis">{code.institution}</p>
        <p class="t-body-sm muted">Comando sin usar · vence {formatWhen(new Date(code.expires_at), now)}</p>
      </Row>
    {/each}
  </ul>
{/if}

<style>
  .muted {
    color: var(--ink-alpha-64);
  }

  .empty {
    padding-block: 24px;
  }

  .ellipsis {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
