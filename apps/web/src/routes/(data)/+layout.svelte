<script lang="ts">
  import { page } from "$app/state";

  import AppShell from "#lib/components/AppShell.svelte";

  let { data, children } = $props();

  // The quake and forecast records are public, so a signed-out reader gets the same tool frame
  // as the app, with a sign-in button in place of the account menu.
  const full = $derived(page.route.id?.startsWith("/(data)/(map)/") ?? false);
</script>

<AppShell user={data.user} {full}>
  {@render children()}
</AppShell>
