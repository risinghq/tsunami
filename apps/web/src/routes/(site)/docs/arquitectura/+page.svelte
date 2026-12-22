<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Tsunami es un sitio web, un servicio de cálculo y varios equipos de cálculo que corren el modelo. Esta página explica
  qué parte hace qué, para que entienda dónde están sus datos y por qué una simulación espera.
</p>

<h2>Las piezas</h2>
<ol class="flow">
  <li><strong>Sitio web.</strong> Las páginas que usted ve, las cuentas y el formulario. Nunca corre el modelo.</li>
  <li>
    <strong>Servicio de cálculo.</strong> Recibe cada simulación, la guarda en la base de datos y la pone en una cola.  </li>
  <li>
    <strong>Equipos de cálculo.</strong> Toman simulaciones de la cola, corren el modelo y suben los archivos. Algunos
    están en instituciones aliadas: se conectan hacia afuera y no tienen acceso a la base de datos.
  </li>
  <li>
    <strong>Almacenamiento.</strong> Guarda los mapas, mareogramas y PDF. Usted los descarga con un enlace firmado que
    vence a los 15 minutos.
  </li>
</ol>

<h2>Los datos externos</h2>
<ScrollRegion label="Datos externos">
  <table>
    <thead><tr><th>Fuente</th><th>Qué aporta</th><th>Cada cuánto</th></tr></thead>
    <tbody>
      <tr><td>IGP, red de acelerógrafos</td><td>Los sismos del Perú y su sacudimiento</td><td>Cada 5 minutos</td></tr>
      <tr><td>USGS</td><td>Sismos M6.5+ cerca del mar en el Pacífico, para los pronósticos</td><td>Tras cada consulta al IGP</td></tr>
      <tr><td>ETOPO 2022 (NOAA)</td><td>La profundidad del mar para el modelo Pronóstico</td><td>Fija</td></tr>
      <tr>
        <td><a href="/docs/modelos#elevacion">DeltaDTM, GEM-15 y GLO-30</a></td>
        <td>La altura del suelo para la inundación</td>
        <td>Fija</td>
      </tr>
      <tr><td>Global CMT</td><td>Rumbo y buzamiento de la falla</td><td>Fija</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h2>Por qué una simulación espera</h2>
<p>
  Cada equipo corre una simulación a la vez. Si hay más simulaciones que equipos, las demás esperan en la cola en el
  orden en que llegaron. La página muestra «En cola» hasta que un equipo la toma.
</p>
<p>
  Las simulaciones con inundación tardan más de una hora, así que las toman equipos dedicados a ellas y no retrasan a
  las demás.
</p>

<h2>Aportar un equipo</h2>
<p>
  Cualquier persona con cuenta puede sumar una computadora con Docker. En
  <a href="/machines">Aportar un equipo</a> crea un comando, lo ejecuta en esa computadora y el equipo aparece en su
  lista. Un administrador lo aprueba antes de que reciba simulaciones. Puede retirarlo cuando quiera.
</p>

<h2>Código abierto</h2>
<p>
  Todo el código, del modelo al sitio, está en
  <a href="https://github.com/risinghq/tsunami">github.com/risinghq/tsunami</a> bajo licencia MIT. El mismo cálculo corre
  en su computadora con la línea de comandos <code>tsdhn</code>.
</p>
