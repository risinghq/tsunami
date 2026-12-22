<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";

  const REPO = "https://github.com/risinghq/tsunami";
</script>

<p class="lead">
  El cálculo del sitio es el mismo que corre la línea de comandos <code>tsdhn</code>. Con ella puede repetir una
  simulación en su computadora, cambiar un dato y comparar.
</p>

<h2>Instalar</h2>
<p>Necesita <a href="https://mise.jdx.dev">mise</a>. En una copia del <a href={REPO}>repositorio</a>:</p>
<pre><code>mise install
mise run install
uv run tsdhn assets install</code></pre>
<p><code>uv run tsdhn doctor</code> dice si encontró los datos del modelo.</p>

<h2>Correr una simulación</h2>
<p>El sismo de Pisco 2007 con el modelo Pronóstico:</p>
<pre><code
  >uv run tsdhn run --mw 8.0 --depth 39 --lat -13.4 --lon -76.6 --origin 2007-08-15T23:40:57Z</code
></pre>
<p>
  Los resultados quedan en <code>jobs/&lt;fecha y hora&gt;</code>. Con <code>--model legacy</code> corre el
  procedimiento DHN y sus PDF. Con <code>--coast callao</code> agrega la inundación de esa costa.
  <code>uv run tsdhn run --help</code> lista todas las opciones.
</p>

<h2>Repetir la validación</h2>
<p>
  Los sismos de <a href="/docs/validacion">Validación y límites</a> se repiten con un comando, que descarga los
  registros de las boyas y los mareógrafos y compara:
</p>
<pre><code>uv run python -m tsunami.events --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc</code></pre>
<p>
  <a href="{REPO}/blob/master/docs/events.md">Worked events</a> explica las fuentes que compara y sus resultados.
</p>

<h2>Datos de entrada</h2>
<ScrollRegion label="Datos de entrada">
  <table>
    <thead><tr><th>Fuente</th><th>Qué aporta</th></tr></thead>
    <tbody>
      <tr><td>Grilla del Pacífico de la DHN</td><td>La profundidad del mar para el modelo DHN</td></tr>
      <tr><td>ETOPO 2022 (NOAA)</td><td>La profundidad del mar para el modelo Pronóstico</td></tr>
      <tr>
        <td><a href="/docs/modelos#elevacion">DeltaDTM, GEM-15 y GLO-30</a></td>
        <td>La altura del suelo para la inundación</td>
      </tr>
      <tr><td>Global CMT</td><td>Rumbo y buzamiento de la falla</td></tr>
      <tr><td>USGS e IGP</td><td>Los sismos de los pronósticos automáticos</td></tr>
      <tr><td>IGP, red de acelerógrafos</td><td>Los sismos del Perú y su sacudimiento</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h2>Documentación técnica</h2>
<p>El detalle de cada método está en el repositorio, en inglés:</p>
<ul>
  <li>
    <a href="{REPO}/blob/master/docs/science.md">Science</a>: unidades, reglas numéricas y cómo se arma cada reporte.
  </li>
  <li>
    <a href="{REPO}/blob/master/docs/flood.md">Flood</a>: el modelo de inundación y las pruebas NTHMP que pasa.
  </li>
  <li>
    <a href="{REPO}/blob/master/docs/hazard.md">Hazard</a>: el peligro de tsunami a 50 años en los puertos del Perú
    central.
  </li>
  <li>
    <a href="{REPO}/blob/master/docs/chorrillos.md">Chorrillos</a>: la inundación de Chorrillos frente a GeoClaw y a un
    estudio publicado.
  </li>
  <li>
    <a href="{REPO}/blob/master/docs/parity.md">Parity</a>: la comparación con los programas originales en MATLAB y
    Fortran.
  </li>
</ul>

<h2 id="como-citar">Cómo citar</h2>
<p>Cite el sitio con la fecha en que obtuvo el resultado:</p>
<pre><code>Tsunami. rising.sh. https://tsunami.rising.sh (consultado el 15 de enero de 2027).</code></pre>
<p>
  Si corrió el cálculo en su computadora, cite el repositorio y la versión o el commit que usó. El código tiene licencia
  MIT. Cite también los métodos en que se apoya: Papazachos et al. (2004) para el tamaño de la falla, Okada (1985) para
  la deformación y el esquema TUNAMI-F1 para la propagación. <a href="/docs/teoria">El modelo físico</a> los describe.
</p>
