<script lang="ts">
  import ArrowIcon from "#lib/components/ui/ArrowIcon.svelte";
  import Status from "#lib/components/ui/Status.svelte";
  import { formatCoordinates, formatMagnitude, formatWhen } from "#lib/format.js";
  import type { SimulationSummary } from "#lib/simulation-summary.js";

  /** One row per run, each a link to its page. A row names its status only while there is no result. */
  let { simulations }: { simulations: SimulationSummary[] } = $props();
</script>

<ul>
  {#each simulations as sim (sim.id)}
    <li>
      <a href="/simulations/{sim.id}" class="row gutter" class:pending={sim.status !== "completed"}>
        <div class="main">
          <p class="t-label-lg num title">
            Mw {formatMagnitude(sim.magnitude)}
            <span class="muted coords">· {formatCoordinates(sim.latitude, sim.longitude)}</span>
          </p>
          <p class="t-body-sm muted detail">
            {#if sim.progress}
              {sim.progress.label}
              {#if sim.progress.position}<span class="step">· {sim.progress.position}</span>{/if}
            {:else}
              {sim.warning ?? "Sin estimado"}
            {/if}
          </p>
        </div>
        <div class="side">
          {#if sim.status !== "completed"}<Status status={sim.status} />{/if}
          <time
            class="t-body-sm muted"
            datetime={sim.createdAt.toISOString()}
            title={sim.createdAt.toLocaleString("es-PE")}
          >
            {formatWhen(sim.createdAt)}
          </time>
        </div>
        <ArrowIcon class="arrow" />
      </a>
    </li>
  {/each}
</ul>

<style>
  li + li {
    border-top: 1px solid var(--border-faint);
  }

  li:last-child {
    border-bottom: 1px solid var(--border-faint);
  }

  .row {
    display: flex;
    min-height: 88px;
    align-items: center;
    gap: 16px;
    padding-block: 14px;
    transition: background-color 0.15s;
  }

  .row:hover {
    background: var(--ink-alpha-2);
  }

  .main {
    min-width: 0;
    flex: 1;
  }

  .coords {
    font-weight: 400;
  }

  .coords,
  .step {
    white-space: nowrap;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .side {
    display: flex;
    flex-shrink: 0;
    flex-direction: column;
    align-items: flex-end;
    gap: 2px;
  }

  .row :global(.arrow) {
    display: none;
    flex-shrink: 0;
    color: var(--ink-alpha-48);
    transition:
      transform 0.2s,
      color 0.2s;
  }

  .row:hover :global(.arrow) {
    color: var(--ink);
    transform: translateX(2px);
  }

  /* A phone gives the warning the row's full width, under the magnitude and the time. */
  @media (max-width: 639px) {
    .row {
      display: grid;
      grid-template-columns: 1fr auto;
      align-content: center;
      align-items: baseline;
      gap: 4px 12px;
    }

    .main {
      display: contents;
    }

    .detail {
      grid-row: 2;
      grid-column: 1 / -1;
    }

    /* The status and the time take two lines, so the short progress line sits beside them. */
    .pending .detail {
      grid-column: 1;
    }

    .pending .side {
      grid-row: 1 / 3;
    }
  }

  @media (min-width: 640px) {
    .title,
    .detail {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .row :global(.arrow) {
      display: block;
    }
  }
</style>
