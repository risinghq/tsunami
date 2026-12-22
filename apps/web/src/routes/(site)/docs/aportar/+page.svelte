<script lang="ts">
  const REPO = "https://github.com/risinghq/tsunami";
</script>

<p class="lead">
  Puede aportar a Tsunami de dos formas: con una computadora que corra simulaciones o con cambios al código. Todo el
  código, del modelo al sitio, es abierto y tiene licencia MIT.
</p>

<h2>Las piezas</h2>
<ol class="flow">
  <li><strong>Sitio web.</strong> Las páginas, las cuentas y el formulario. Nunca corre el modelo.</li>
  <li><strong>Servicio de cálculo.</strong> Recibe cada simulación, la guarda en la base de datos y la pone en una cola.</li>
  <li>
    <strong>Equipos de cálculo.</strong> Toman simulaciones de la cola, corren el modelo y suben los archivos. Algunos
    están en instituciones aliadas: se conectan hacia afuera y no tienen acceso a la base de datos.
  </li>
  <li>
    <strong>Almacenamiento.</strong> Guarda los mapas, mareogramas y PDF. Cada descarga usa un enlace firmado que vence a
    los 15 minutos.
  </li>
</ol>

<h2>Aportar un equipo</h2>
<p>
  Cualquier persona con cuenta puede sumar una computadora con Docker. En <a href="/machines">Aportar un equipo</a> crea
  un comando, lo ejecuta en esa computadora y el equipo aparece en su lista. Un administrador lo aprueba antes de que
  reciba simulaciones. Puede retirarlo cuando quiera.
</p>

<h2>Cambiar el código</h2>
<p>
  El código está en <a href={REPO}>github.com/risinghq/tsunami</a>. La documentación para desarrollar está en inglés,
  junto al código:
</p>
<ul>
  <li><a href="{REPO}/blob/master/.github/contributing.md">Contributing</a>: preparar el entorno, probar y enviar un cambio.</li>
  <li><a href="{REPO}/blob/master/docs/architecture.md">Architecture</a>: qué hace cada componente y dónde está su código.</li>
  <li><a href="{REPO}/blob/master/docs/pipeline.md">Pipeline</a>: las etapas de una simulación y sus archivos.</li>
  <li><a href="{REPO}/blob/master/docs/testing.md">Testing</a>: qué prueba responde a qué pregunta.</li>
</ul>

<h2>Tareas comunes</h2>
<ul>
  <li><a href="{REPO}/blob/master/docs/deploy.md#flood-coasts">Agregar una costa</a> para la inundación.</li>
  <li><a href="{REPO}/blob/master/docs/deploy.md#add-a-worker-host">Sumar un servidor</a> a la cola de cálculo.</li>
  <li>
    <a href="{REPO}/blob/master/docs/performance.md#kernel-seam">Agregar un núcleo de cálculo</a>, por ejemplo para
    una GPU.
  </li>
  <li>
    Agregar una página a esta guía: cree <code>apps/web/src/routes/(site)/docs/&lt;nombre&gt;/+page.svelte</code> y
    regístrela en <code>apps/web/src/lib/docs.ts</code>.
  </li>
</ul>
