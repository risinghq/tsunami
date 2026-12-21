<script lang="ts">
  interface Props {
    label: string;
    value: string;
    detail?: string;
  }

  let { label, value, detail }: Props = $props();
</script>

<div class="figure">
  <span class="t-body-sm label">{label}</span>
  <span class="t-h4 value">{value}</span>
  {#if detail}<span class="t-body-sm">{detail}</span>{/if}
</div>

<style>
  .figure {
    display: flex;
    flex: 1 1 auto;
    flex-direction: column;
    gap: 2px;
    padding: 12px 14px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
  }

  .label {
    color: var(--ink-alpha-64);
  }

  .value {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
</style>
