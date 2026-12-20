<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Desde que envía el formulario hasta que descarga los mapas, la simulación pasa por una cola y por un equipo de
  cálculo que corre el modelo. La página de la simulación muestra cada etapa mientras ocurre.
</p>

<h2>El recorrido</h2>
<ol class="flow">
  <li>
    <strong>Envío.</strong> El sitio revisa los datos del sismo y los pasa al servicio de cálculo. La simulación queda
    <em>En cola</em>.
  </li>
  <li>
    <strong>Cola.</strong> Un equipo libre la toma. Si todos están ocupados, la página dice «Esperando su turno en la
    cola».
  </li>
  <li>
    <strong>Parámetros.</strong> El equipo calcula la falla y las horas de llegada estimadas. Estas ya aparecen en la
    página.
  </li>
  <li>
    <strong>Propagación.</strong> La etapa larga: la ola viaja por la grilla del Pacífico. El equipo guarda un punto de
    control cada 2 000 pasos, así que un corte no hace empezar de cero.
  </li>
  <li>
    <strong>Mapas y archivos.</strong> El equipo dibuja los resultados, los sube al almacenamiento y recién entonces
    marca la simulación como <em>Completada</em>.
  </li>
</ol>

<h2>Etapas del modelo DHN</h2>
<p>La barra de avance de la página sigue estas etapas, en este orden:</p>
<ScrollRegion label="Etapas del modelo DHN">
  <table>
    <thead><tr><th>Etapa</th><th>Qué hace</th><th>Archivo</th></tr></thead>
    <tbody>
      <tr><td>Plano de falla</td><td>Largo, ancho, deslizamiento, rumbo y buzamiento</td><td></td></tr>
      <tr><td>Deformación del fondo marino</td><td>Solución de Okada sobre la grilla</td><td></td></tr>
      <tr><td>Propagación del tsunami</td><td>≈ 33 600 pasos de 3 s</td><td><code>green.dat</code>, <code>zmax_a.grd</code></td></tr>
      <tr><td>Mapa de alturas máximas</td><td>Dibuja la altura máxima</td><td><code>maxola.pdf</code></td></tr>
      <tr><td>Mareogramas por puerto</td><td>Nivel del mar en Talara, Callao y Matarani</td><td><code>mareograma.svg</code></td></tr>
      <tr><td>Grilla de tiempos de arribo</td><td>Camino más rápido a cada celda</td><td></td></tr>
      <tr><td>Mapa de tiempos de arribo</td><td>Dibuja las isócronas</td><td><code>ttt.pdf</code></td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>El modelo Pronóstico tiene una sola etapa, la propagación, y dibuja sus mapas en la página en lugar de un PDF.</p>

<h2>Cuánto tarda</h2>
<ul>
  <li>
    <strong>Pronóstico:</strong> alrededor de un minuto de cálculo para un sismo como Pisco 2007 (1.9 millones de
    celdas).
  </li>
  <li>
    <strong>DHN:</strong> 12 min 40 s en la corrida de referencia, desde la cola hasta el final, con 554 MiB de memoria y
    1.86 MB de archivos.
  </li>
</ul>
<p>Si hay otras simulaciones en cola, súmele la espera. Puede cerrar la página: el avance queda en Simulaciones.</p>

<h2>Si algo falla</h2>
<p>
  Un error de infraestructura, como un equipo que se reinicia, se reintenta solo hasta tres veces. Un error del
  cálculo marca la simulación como <em>Falló</em> y la página muestra el motivo.
</p>

<h2>Cuánto se guardan los resultados</h2>
<p>
  Los archivos de una simulación se guardan 90 días. Cada enlace de descarga vale 15 minutos; la página genera uno
  nuevo cada vez que hace clic. Los pronósticos automáticos no vencen.
</p>
