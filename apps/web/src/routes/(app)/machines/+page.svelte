<script lang="ts">
  import { enhance } from "$app/forms";

  import CopyCommand from "#lib/components/CopyCommand.svelte";
  import PageHeader from "#lib/components/PageHeader.svelte";
  import Alert from "#lib/components/ui/Alert.svelte";
  import Button from "#lib/components/ui/Button.svelte";
  import Field from "#lib/components/ui/Field.svelte";
  import { formatWhen } from "#lib/format.js";
  import { PAUSE_COMMAND, REMOVE_COMMAND, RESUME_COMMAND, setupCommand } from "#lib/machine-setup.js";

  let { data, form } = $props();

  const now = $derived(data.loadedAt);
  const machines = $derived(data.lent.workers.filter((worker) => !worker.revoked_at));
  const when = (iso: string) => formatWhen(new Date(iso), now);

  type Machine = (typeof machines)[number];

  function presence(machine: Machine): string {
    if (!machine.approved_at) return "Pendiente de aprobación";
    if (machine.online) return machine.jobs.length > 0 ? "En línea, calculando" : "En línea";
    if (machine.last_seen_at) return `Última señal ${when(machine.last_seen_at)}`;
    return "Aún no se conecta";
  }

  function remove(machine: Machine) {
    const question = `¿Retirar ${machine.name}? Dejará de recibir simulaciones. Para volver a aportarlo necesitará un comando nuevo.`;
    if (!confirm(question)) return;
    (document.getElementById(`remove-${machine.worker_id}`) as HTMLFormElement).requestSubmit();
  }

  // The command carries a secret; it is shown once, after the form that created it.
  let issued = $state<{ code: string; institution: string; expires_at: string } | null>(null);
</script>

<svelte:head><title>Aportar un equipo · Tsunami</title></svelte:head>

<PageHeader compact>
  {#snippet title()}Aportar un equipo{/snippet}
</PageHeader>

<div class="page-content">
  <div class="gutter body">
    <p class="t-body-lg lead">
      Las simulaciones corren en computadoras que aportan personas e instituciones. Un equipo con Docker
      calcula simulaciones de todos los usuarios mientras está encendido, y usted puede retirarlo cuando quiera.
    </p>

    <section aria-labelledby="mine-title">
      <h2 id="mine-title" class="t-label-lg">Sus equipos</h2>
      {#if form?.removeError}
        <Alert tone="error">{form.removeError}</Alert>
      {/if}
      {#if machines.length === 0 && data.lent.open_enrollments.length === 0}
        <p class="t-body-md muted">Todavía no aporta ningún equipo.</p>
      {:else}
        <ul class="list">
          {#each machines as machine (machine.worker_id)}
            <li class="row">
              <div class="main">
                <p class="t-label-lg ellipsis">{machine.name}</p>
                <p class="t-body-sm muted">
                  <span
                    class="dot"
                    class:online={machine.online && machine.approved_at}
                    class:pending={!machine.approved_at}
                    aria-hidden="true"
                  ></span>{presence(machine)} · {machine.institution}
                </p>
              </div>
              <form id="remove-{machine.worker_id}" method="POST" action="?/remove" use:enhance hidden>
                <input type="hidden" name="worker_id" value={machine.worker_id} />
              </form>
              <Button type="button" variant="tertiary" onclick={() => remove(machine)}>Retirar</Button>
            </li>
          {/each}
          {#each data.lent.open_enrollments as code (code.id)}
            <li class="row">
              <div class="main">
                <p class="t-label-lg ellipsis">{code.institution}</p>
                <p class="t-body-sm muted">Comando sin usar · vence {when(code.expires_at)}</p>
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </section>

    <section aria-labelledby="connect-title">
      <h2 id="connect-title" class="t-label-lg">Conectar un equipo</h2>
      <ol class="steps t-body-md">
        <li>
          Prepare una computadora con Linux x86_64 y
          <a href="https://docs.docker.com/engine/install/" rel="external">Docker</a>, o Windows con Docker Desktop.
          Necesita salida a internet por HTTPS y alrededor de 1 GB de memoria libre por simulación.
        </li>
        <li>Cree el comando de instalación. Sirve para un equipo y vence en 7 días.</li>
        <li>
          Ejecútelo en esa computadora. El equipo aparece en «Sus equipos»
          {#if data.user.admin}y empieza a recibir simulaciones.{:else}y empieza a recibir simulaciones cuando un
            administrador lo apruebe.{/if}
          La primera vez, Docker avisa que no encuentra <code class="t-mono-xs">tsdhn-worker</code>. Es normal.
        </li>
      </ol>
      <p class="t-body-sm muted">
        El comando instala un actualizador que controla Docker en ese equipo. Lo usa para descargar cada versión
        nueva y cambiarla cuando no hay una simulación en curso.
      </p>

      {#if issued}
        <div class="issued">
          <p class="t-body-sm muted">
            Comando para {issued.institution}. Solo se muestra ahora y vence {when(issued.expires_at)}.
          </p>
          <CopyCommand command={setupCommand(issued.code, data.origin)} />
          <div>
            <Button type="button" variant="tertiary" onclick={() => (issued = null)}>Listo</Button>
          </div>
        </div>
      {:else}
        <form
          method="POST"
          action="?/create"
          class="create"
          use:enhance={() =>
            async ({ result, update }) => {
              await update({ reset: false });
              if (result.type === "success" && result.data?.enrollment) {
                issued = result.data.enrollment as typeof issued;
              }
            }}
        >
          <Field label="¿Quién aporta el equipo?" hint="Su nombre o el de su institución." error={form?.createError}>
            {#snippet children(props)}
              <input
                {...props}
                name="institution"
                maxlength="80"
                autocomplete="organization"
                value={form?.institution ?? data.user.name}
                class="control"
              />
            {/snippet}
          </Field>
          <div><Button type="submit">Crear comando</Button></div>
        </form>
      {/if}
    </section>

    {#if data.lent.workers.length > 0}
      <section aria-labelledby="stop-title">
        <h2 id="stop-title" class="t-label-lg">Pausar o desinstalar</h2>
        <p class="t-body-md">
          Ejecute estos comandos en el equipo. Si estaba calculando una simulación, esta vuelve a la cola y la toma
          otro equipo.
        </p>
        <p class="t-body-md">Pausar:</p>
        <CopyCommand command={PAUSE_COMMAND} />
        <p class="t-body-md">Reanudar:</p>
        <CopyCommand command={RESUME_COMMAND} />
        <p class="t-body-md">Desinstalar, después de retirarlo de «Sus equipos»:</p>
        <CopyCommand command={REMOVE_COMMAND} />
      </section>
    {/if}
  </div>
</div>

<style>
  .body {
    display: flex;
    max-width: 720px;
    flex-direction: column;
    gap: 40px;
    padding-block: 24px 64px;
  }

  section {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .list {
    border-block: 1px solid var(--border-faint);
  }

  li.row + li.row {
    border-top: 1px solid var(--border-faint);
  }

  .row {
    display: flex;
    align-items: center;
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

  .dot.pending {
    background: var(--warn-line);
  }

  .steps {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-left: 1.25em;
    list-style: decimal;
  }

  .create,
  .issued {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  code {
    padding: 2px 6px;
    border-radius: 4px;
    background: var(--ink-alpha-4);
  }
</style>
