<script lang="ts">
  import DotSpinner from "#lib/components/ui/DotSpinner.svelte";
  import type { Milestone } from "#lib/simulation-status.js";

  interface Props {
    milestones: Milestone[];
    /** How long this kind of run takes. */
    duration: string;
    reconnecting: boolean;
    lostStream: boolean;
    onretry: () => void;
  }

  let { milestones, duration, reconnecting, lostStream, onretry }: Props = $props();
</script>

<section aria-labelledby="progress-title" class="progress">
  <h2 id="progress-title" class="t-label-lg">Avance</h2>
  <ol class="milestones" aria-live="polite">
    {#each milestones as step (step.label)}
      <li class="milestone {step.state}" aria-current={step.state === "current" ? "step" : undefined}>
        <span class="mark" aria-hidden="true">
          {#if step.state === "current"}
            <DotSpinner />
          {:else if step.state === "done"}
            <svg fill="none" height="10" viewBox="0 0 10 10" width="10">
              <path
                d="M2 5.25L4 7.25L8 3"
                stroke="currentColor"
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="1.5"
              />
            </svg>
          {/if}
        </span>
        <span class="t-body-md">{step.label}</span>
        {#if step.percent !== null}
          <!-- The list announces each milestone, not each percent. -->
          <span class="t-body-sm num muted" aria-live="off">{step.percent}%</span>
        {/if}
      </li>
    {/each}
  </ol>
  <p class="t-body-sm muted">
    {duration}
    Puede cerrar esta página: la simulación sigue y la encontrará en
    <a href="/simulations" class="link">Simulaciones</a>.
  </p>
  {#if reconnecting}<p class="t-body-sm warn">Reconectando…</p>{/if}
  {#if lostStream}
    <p class="t-body-sm warn">
      Se perdió la conexión con el avance.
      <button type="button" class="retry" onclick={onretry}>Reintentar</button>
    </p>
  {/if}
</section>

<style>
  .progress {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .milestones {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .milestone {
    display: flex;
    align-items: center;
    gap: 12px;
    color: var(--ink-alpha-48);
    transition: color 0.3s;
  }

  .milestone.done,
  .milestone.current {
    color: var(--ink);
  }

  .mark {
    display: grid;
    width: 20px;
    height: 20px;
    flex: none;
    place-items: center;
    border: 1px solid var(--border-faint);
    border-radius: 50%;
    color: var(--tide-ink);
  }

  .done .mark {
    border-color: var(--tide-100);
    background: color-mix(in srgb, var(--tide-100) 10%, transparent);
  }

  /* The spinner fills the whole 20px mark, which a border would shrink to 18px. */
  .current .mark {
    border: 0;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .link {
    color: var(--tide-ink);
    text-decoration: underline;
    text-underline-offset: 3px;
    text-decoration-color: var(--ink-alpha-48);
  }

  .link:hover {
    text-decoration-color: currentcolor;
  }

  .warn {
    color: var(--warn);
  }

  .retry {
    min-height: 44px;
    color: var(--tide-ink);
    font-weight: 450;
  }

  .retry:hover {
    text-decoration: underline;
  }
</style>
