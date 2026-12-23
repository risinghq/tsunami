<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Una simulación responde qué pasa si ocurre un sismo dado. Este estudio responde otra pregunta: qué tan probable es que
  un tsunami del Perú central alcance cierta altura en un puerto en los próximos 50 años.
</p>

<h2>El resultado</h2>
<p>
  La tabla da la probabilidad de que al menos un tsunami llegue a cada altura en 50 años. La altura es la del mar frente
  al puerto, no la profundidad del agua en tierra.
</p>
<ScrollRegion label="Probabilidad en 50 años de alcanzar cada altura, por puerto">
  <table>
    <thead><tr><th>Puerto</th><th>0.3 m</th><th>1 m</th><th>2 m</th><th>4 m</th><th>8 m</th></tr></thead>
    <tbody class="num">
      <tr><td>Chimbote</td><td>76 %</td><td>36 %</td><td>21 %</td><td>7 %</td><td>&lt; 1 %</td></tr>
      <tr><td>Huacho</td><td>77 %</td><td>60 %</td><td>36 %</td><td>13 %</td><td>&lt; 1 %</td></tr>
      <tr><td>Callao</td><td>75 %</td><td>53 %</td><td>28 %</td><td>6 %</td><td>&lt; 1 %</td></tr>
      <tr><td>Chorrillos</td><td>77 %</td><td>57 %</td><td>31 %</td><td>9 %</td><td>&lt; 1 %</td></tr>
      <tr><td>Pisco</td><td>65 %</td><td>35 %</td><td>17 %</td><td>4 %</td><td>&lt; 1 %</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h2>Cómo se calcula</h2>
<ol>
  <li>
    <strong>La zona.</strong> El contacto entre las placas frente al Perú central, de 640 km de largo, se divide en ocho
    tramos de 80 km. Su profundidad y su inclinación vienen del modelo Slab2.
  </li>
  <li>
    <strong>Los sismos.</strong> Cada tramo tiene un tiempo medio entre rupturas y los años que lleva sin romper, contados
    hasta 2024. Los tramos vecinos tienden a romper juntos, y así salen los sismos mayores. El cálculo sortea un millón
    de futuros de 50 años.
  </li>
  <li>
    <strong>Las fallas.</strong> Hay 433 posiciones y tamaños posibles. Para cada una se prueban 100 formas de repartir
    el deslizamiento, porque un sismo real rompe en parches.
  </li>
  <li>
    <strong>Las olas.</strong> Cada falla se propaga con las ecuaciones lineales, en celdas de 1.8 km, y se anota la mayor
    altura frente a cada puerto.
  </li>
</ol>
<p>El modelo de sismos es el de Davila y otros (2025). El reparto en parches sigue a LeVeque y otros (2016).</p>

<h2>Qué sismos salen</h2>
<p>Probabilidad de que ocurra al menos un sismo de cada tamaño en 50 años:</p>
<ScrollRegion label="Probabilidad en 50 años de cada magnitud">
  <table>
    <thead><tr><th>Tramos que rompen</th><th>Mw</th><th>En 50 años</th><th>Ola media en Chorrillos</th></tr></thead>
    <tbody class="num">
      <tr><td>1</td><td>7.5</td><td>53 %</td><td>0.2 m</td></tr>
      <tr><td>2</td><td>7.9</td><td>35 %</td><td>0.8 m</td></tr>
      <tr><td>3</td><td>8.2</td><td>25 %</td><td>1.7 m</td></tr>
      <tr><td>4</td><td>8.5</td><td>14 %</td><td>3.0 m</td></tr>
      <tr><td>5</td><td>8.6</td><td>8 %</td><td>4.4 m</td></tr>
      <tr><td>6</td><td>8.8</td><td>2 %</td><td>5.8 m</td></tr>
      <tr><td>7</td><td>8.9</td><td>&lt; 1 %</td><td>6.7 m</td></tr>
      <tr><td>8</td><td>9.0</td><td>&lt; 1 %</td><td>7.5 m</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>La ola media es la mediana: la mitad de las fallas de ese tamaño da más y la otra mitad, menos.</p>

<h2>Por qué importan los parches</h2>
<p>
  Con un deslizamiento parejo, la probabilidad de 4 metros en Chorrillos es 4.8 %. Con parches sube a 8.7 %, porque un
  parche cerca del puerto levanta más agua ahí. Por debajo de 2 metros la diferencia es pequeña. Suponer una falla pareja
  se queda corto justo en las olas raras y grandes.
</p>
<p>
  Aun así, los parches no cubren todo. En cinco registros de boyas de cuatro sismos reales, tres quedaron por encima de
  las 100 fallas probadas y uno por debajo de todas. La cola alta de este estudio es un mínimo, no un máximo.
</p>

<h2>Frente al estudio publicado</h2>
<p>
  La frecuencia de los sismos coincide: Davila y otros dan menos de 2 % a las rupturas de Mw 8.8 o más, y aquí son
  1.67 %. Las olas mayores en Chorrillos también: ellos llegan a 8 m como máximo y aquí, con deslizamiento parejo, van de
  6.1 a 7.3 m.
</p>
<p>
  Las probabilidades no se comparan una a una. Ellos miden la profundidad del agua en tierra con celdas de 15 metros.
  Aquí se mide el nivel del mar en una celda de 1.8 km, así que cuentan también los tsunamis que no pasan de la orilla.
</p>

<h2>Límites</h2>
<ul>
  <li>
    Solo cuenta los sismos del Perú central. Un tsunami de Chile, del norte del Perú o del otro lado del Pacífico no está
    en estos números.
  </li>
  <li>La celda de 1.8 km no ve cómo crece la ola dentro de una bahía.</li>
  <li>La inclinación de la falla cambia con la profundidad, pero su rumbo es uno solo.</li>
  <li>Las probabilidades valen desde 2024. Un sismo grande en la zona las cambia.</li>
</ul>
<p>
  Para repetir el estudio en su computadora, vea <a href="/docs/reproducir">Reproducir y citar</a>. Para ver hasta dónde
  entraría el agua, vea <a href="/docs/inundacion">Cómo se calcula la inundación</a>.
</p>

<h2>Fuentes</h2>
<ul>
  <li>
    Davila et al. (2025), <a href="https://doi.org/10.20965/jdr.2025.p0922">doi:10.20965/jdr.2025.p0922</a>: el modelo de
    sismos.
  </li>
  <li>
    Hayes et al. (2018), <a href="https://doi.org/10.1126/science.aat4723">doi:10.1126/science.aat4723</a>: la forma de
    la zona, Slab2.
  </li>
  <li>LeVeque et al. (2016), <span lang="en">Pure and Applied Geophysics</span> 173: el deslizamiento en parches.</li>
</ul>
