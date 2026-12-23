<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Una simulación usa uno de dos modelos, y los dos parten de la misma falla. Con Pronóstico puede pedir además la
  inundación de un tramo de costa, sobre el modelo de elevación que elija.
</p>

<table>
  <thead><tr><th></th><th>Pronóstico</th><th>DHN</th></tr></thead>
  <tbody>
    <tr><td>Tarda</td><td>Unos minutos</td><td>Unos 15 minutos</td></tr>
    <tr><td>Mapa en la página</td><td>Altura, arribo y evolución</td><td>Altura, arribo y evolución</td></tr>
    <tr><td>Mareogramas</td><td>En la página, por puerto</td><td>Archivos SVG, por puerto</td></tr>
    <tr><td>Mapas en PDF</td><td>No</td><td>Altura máxima y tiempos de arribo</td></tr>
    <tr><td>Inundación de una costa</td><td>Opcional, suma de una a tres horas</td><td>No</td></tr>
  </tbody>
</table>

<h2>Pronóstico</h2>
<p>
  Calcula la propagación de la ola por todo el Pacífico y dibuja los resultados en el mapa de la página. Úselo para
  explorar varios escenarios o para tener una respuesta pronto.
</p>

<h2>DHN</h2>
<p>
  Repite el procedimiento con que la DHN prepara sus informes y entrega los mismos mapas en PDF y los mareogramas.
  Úselo cuando necesite guardar los archivos o compararlos con los de la DHN.
</p>

<h2>Cuál elegir</h2>
<p>
  Empiece con <strong>Pronóstico</strong>. Si el resultado le sirve y necesita los archivos, simule el mismo sismo con
  <strong>DHN</strong>. Pida la inundación cuando ya tenga el sismo que le interesa, porque tarda mucho más.
</p>

<h2 id="inundacion">Inundación de una costa</h2>
<p>
  El modelo Pronóstico puede seguir la ola hasta tierra en una costa preparada: Chimbote, Callao, Chorrillos o Pisco.
  Cerca de la orilla usa celdas de unos 30 metros y calcula hasta dónde entra el agua y qué profundidad alcanza.
</p>
<p>El sismo tiene que estar al alcance de la costa que elija. El formulario le avisa cuando no lo está.</p>
<p>
  También elige el nivel del mar sobre el que llega la ola. La pleamar media es el promedio de las mareas altas, entre 27
  y 33 centímetros sobre el nivel medio en estas costas, y es lo prudente para planificar. El nivel se queda fijo durante
  toda la simulación: no sube ni baja con la marea.
</p>
<p>
  <a href="/docs/inundacion">Cómo se calcula la inundación</a> explica el método y cuánto se acerca a lo medido en Pisco y
  Chimbote.
</p>

<h2 id="elevacion">Modelos de elevación</h2>
<p>
  Un modelo de elevación da la altura del suelo en cada celda. Uno o dos metros de diferencia cambian hasta dónde entra
  el agua, y por eso puede elegir cuál usar. Para ver cuánto pesa esa elección, simule el mismo sismo con dos modelos y
  compare.
</p>
<ScrollRegion label="Modelos de elevación">
  <table>
    <thead><tr><th>Modelo</th><th>Qué mide</th><th>Costas</th></tr></thead>
    <tbody>
      <tr><td>DeltaDTM</td><td>El suelo, sin edificios ni árboles</td><td>Todas</td></tr>
      <tr><td>GEM-15</td><td>El suelo, sin edificios ni árboles</td><td>Callao, Chorrillos y Pisco</td></tr>
      <tr><td>Copernicus GLO-30</td><td>La superficie, con techos y copas de árboles</td><td>Todas</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h3>DeltaDTM</h3>
<p>
  Es el recomendado. Parte de GLO-30 y le quita edificios y árboles con mediciones láser desde satélite. Solo describe
  terrenos bajos: por encima de 30 metros la simulación usa GLO-30.
</p>

<h3>GEM-15</h3>
<p>
  Es un modelo experimental de Google, hecho con imágenes de satélite de alta resolución. Tiene vacíos, que la
  simulación completa con GLO-30. Úselo como segunda opinión.
</p>

<h3>Copernicus GLO-30</h3>
<p>
  Es un modelo de radar que mide lo más alto de cada celda. En una ciudad, los techos quedan como si fueran suelo y
  frenan el agua, así que la inundación puede salir menor que la real.
</p>

<p>
  Ninguno de los tres se ha comprobado con un levantamiento en estas costas. El fondo del mar viene siempre de ETOPO
  2022.
</p>

<h3>Fuentes y licencias</h3>
<p>Los datos están recortados, llevados a una misma malla y combinados para estas costas.</p>
<ul>
  <li>
    <strong>DeltaDTM</strong>: Pronk et al. (2024),
    <a href="https://doi.org/10.1038/s41597-024-03091-9">doi:10.1038/s41597-024-03091-9</a>, licencia CC BY 4.0.
  </li>
  <li>
    <strong>GEM-15</strong>: Batchu et al. (2026),
    <a href="https://doi.org/10.31223/X55N75">doi:10.31223/X55N75</a>, licencia CC BY 4.0.
  </li>
  <li>
    <strong>GLO-30</strong>:
    <span lang="en">
      produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided
      under COPERNICUS by the European Union and ESA; all rights reserved.
    </span>
  </li>
  <li><strong>ETOPO 2022</strong>: NOAA, dominio público.</li>
</ul>
