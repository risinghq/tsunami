<script lang="ts">
  import { page } from "$app/state";

  import AppShell from "#lib/components/AppShell.svelte";

  let { data, children } = $props();

  // A simulation's form and its result are full-screen maps; every other app page reads as a column.
  const full = $derived(page.route.id?.startsWith("/(app)/(map)/") ?? false);
  // Administración is read at a glance, so on a wide screen it fits the window and its lists scroll.
  const fit = $derived(page.route.id === "/(app)/admin");
</script>

<AppShell user={data.user} {full} {fit}>
  {@render children()}
</AppShell>
