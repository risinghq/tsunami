<script lang="ts">
  import PiscoEstimate from "#lib/components/docs/PiscoEstimate.svelte";
</script>

<p class="lead">
  Esta guía simula el sismo de Pisco del 15 de agosto de 2007 y compara el resultado con lo que midió el mareógrafo del
  Callao. Toma unos minutos.
</p>

<h2>1. Empiece por el estimado</h2>
<p>
  Este mapa ya tiene los datos del sismo de Pisco. Mueva el epicentro o cambie un dato: la hora de llegada a cada puerto
  se calcula al momento y no necesita cuenta. <a href="/docs/datos-del-sismo">Datos del sismo</a> explica cada campo.
</p>
<PiscoEstimate />
<p>
  Para seguir la guía, vuelva a Pisco 2007 y elija <strong>Simular este sismo</strong>.
</p>

<h2>2. Cree una cuenta</h2>
<p>
  La simulación completa necesita una cuenta gratuita. Puede usar su correo con una contraseña, o su cuenta de Google o
  GitHub. Al terminar, se abre el formulario con los datos del sismo ya puestos.
</p>

<h2>3. Elija el modelo</h2>
<p>
  <strong>Pronóstico</strong> está listo en unos minutos. <strong>DHN</strong> sigue el procedimiento de la DHN, tarda
  unos 15 minutos y entrega mapas en PDF y mareogramas para descargar. Vea <a href="/docs/modelos">Modelos</a>.
</p>

<h2>4. Envíe y espere</h2>
<p>
  Elija <strong>Iniciar simulación</strong>. La simulación pasa por estos estados:
</p>
<table>
  <thead><tr><th>Estado</th><th>Qué significa</th></tr></thead>
  <tbody>
    <tr><td>En cola</td><td>Espera un equipo libre.</td></tr>
    <tr><td>En curso</td><td>Se está calculando. La página muestra cada paso.</td></tr>
    <tr><td>Completada</td><td>Los resultados están disponibles.</td></tr>
    <tr><td>Falló</td><td>El cálculo se detuvo. La página dice por qué.</td></tr>
  </tbody>
</table>
<p>Puede cerrar la página. La simulación sigue y queda en su lista de <strong>Simulaciones</strong>.</p>

<h2>5. Lea el resultado</h2>
<p><a href="/docs/resultados">Leer los resultados</a> explica el mapa, las capas y los archivos.</p>

<h2>6. Compare con lo medido</h2>
<p>
  Con el modelo Pronóstico, baje a <strong>Mareogramas</strong> y elija el Callao. La ola más alta de la curva llega a unos
  0.89 m. El mareógrafo del Callao registró 1.08 m. La hora de llegada es la salida más confiable; la altura acierta en
  orden de magnitud. <a href="/docs/validacion">Validación y límites</a> muestra la misma comparación para otros
  sismos y puertos.
</p>
