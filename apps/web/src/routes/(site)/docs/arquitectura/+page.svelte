<p class="lead">
  Tsunami es un sitio web, un servicio de cálculo y un grupo de trabajadores que corren el modelo. Esta página explica
  qué parte hace qué, para que entienda dónde están sus datos y por qué una simulación espera.
</p>

<h2>Las piezas</h2>
<ol class="flow">
  <li><strong>Sitio web.</strong> Las páginas que usted ve, las cuentas y el formulario. Nunca corre el modelo.</li>
  <li>
    <strong>Servicio de cálculo.</strong> Recibe cada simulación, la guarda en la base de datos y la pone en una cola.  </li>
  <li>
    <strong>Trabajadores.</strong> Toman simulaciones de la cola, corren el modelo y suben los archivos. Algunos corren
    en instituciones aliadas: se conectan hacia afuera y no tienen acceso a la base de datos.
  </li>
  <li>
    <strong>Almacenamiento.</strong> Guarda los mapas, mareogramas y PDF. Usted los descarga con un enlace firmado que
    vence a los 15 minutos.
  </li>
</ol>

<h2>Los datos externos</h2>
<div class="scroll">
  <table>
    <thead><tr><th>Fuente</th><th>Qué aporta</th><th>Cada cuánto</th></tr></thead>
    <tbody>
      <tr><td>IGP, red de acelerógrafos</td><td>Los sismos del Perú y su sacudimiento</td><td>Cada 5 minutos</td></tr>
      <tr><td>USGS</td><td>Sismos M7+ en el Pacífico, para los pronósticos</td><td>Tras cada consulta al IGP</td></tr>
      <tr><td>ETOPO 2022 (NOAA)</td><td>La profundidad del mar para el modelo Pronóstico</td><td>Fija</td></tr>
      <tr><td>Global CMT</td><td>Rumbo y buzamiento de la falla</td><td>Fija</td></tr>
    </tbody>
  </table>
</div>

<h2>Por qué una simulación espera</h2>
<p>
  Cada trabajador corre una simulación a la vez. Si hay más simulaciones que trabajadores, las demás esperan en la cola
  en el orden en que llegaron. La página muestra «En cola» hasta que un trabajador la toma.
</p>

<h2>Código abierto</h2>
<p>
  Todo el código, del modelo al sitio, está en
  <a href="https://github.com/risinghq/tsunami">github.com/risinghq/tsunami</a> bajo licencia MIT. El mismo cálculo corre
  en su computadora con la línea de comandos <code>tsdhn</code>.
</p>
