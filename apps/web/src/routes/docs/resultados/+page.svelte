<script lang="ts">
  import { formatCoordinates } from "#lib/format.js";
  import { STATIONS } from "#lib/stations.js";
</script>

<p class="lead">
  Una simulación lista dice cuándo llega la primera ola a cada puerto. Lo demás depende del modelo que eligió.
</p>

<h2 id="puertos">Llegada a los puertos</h2>
<p>
  La tabla lista los {STATIONS.length} puertos de {STATIONS[0].name} a {STATIONS.at(-1)?.name}, del primero en recibir
  la ola al último. Son los puertos con mareógrafo de la costa peruana, y el mapa de una simulación nueva los marca.
  Para cada uno da:
</p>
<ul>
  <li><strong>Llega en</strong>: el tiempo desde el sismo hasta la primera ola.</li>
  <li><strong>Hora UTC</strong>: la hora de llegada. <strong>+1 d</strong> indica el día siguiente.</li>
  <li><strong>Distancia</strong>: del epicentro al puerto.</li>
</ul>
<table>
  <thead><tr><th>Puerto, de norte a sur</th><th>Ubicación</th></tr></thead>
  <tbody>
    {#each STATIONS as station (station.name)}
      <tr><td>{station.name}</td><td class="num">{formatCoordinates(station.lat, station.lon)}</td></tr>
    {/each}
  </tbody>
</table>
<p>
  Los <a href="/docs/datos-del-sismo#puntos-propios">puntos propios</a> que agregue aparecen en la misma tabla, junto a
  los puertos, y en color en el mapa.
</p>
<p>
  Con el modelo Pronóstico, los tiempos salen de la propia simulación. Con el modelo DHN, salen del método de la DHN, el
  mismo que usa el panel Estimado antes de enviar. Por eso los dos pueden diferir en algunos minutos.
</p>

<h2>Mapa</h2>
<p>Los dos modelos dibujan el mismo mapa. Cambie de capa con los botones sobre el mapa.</p>
<ul>
  <li>
    <strong>Altura</strong>: la mayor altura que alcanza el mar en cada punto durante la simulación, en metros. Los
    valores muy bajos no se pintan.
  </li>
  <li><strong>Arribo</strong>: cuánto tarda la ola en llegar a cada punto del océano.</li>
  <li>
    <strong>Evolución</strong>: el mar cada pocos minutos, desde el sismo hasta el final de la simulación. Rojo es el mar
    sobre su nivel y azul, bajo él. Use el botón para reproducir o pausar y la barra para ir a un momento.
  </li>
  <li>
    <strong>Inundación</strong>: la mayor profundidad del agua sobre la tierra, en metros. Aparece solo si pidió la
    inundación de una costa, y acerca el mapa a ella.
  </li>
</ul>
<p>Toque el mar o pase el puntero sobre él para leer el valor de un punto. El punto azul marca el epicentro.</p>
<p>
  El modelo DHN calcula sobre celdas de unos 7 km. El Pronóstico usa celdas de 1,8 km para un sismo frente al Perú y
  más grandes, hasta 7 km, cuando el área cubre medio Pacífico. Por eso el mapa DHN suele verse más grueso cerca de la
  costa.
</p>

<h2>Modelo Pronóstico</h2>
<h3>Estaciones</h3>
<p>
  Muestra la altura del mar en un puerto a lo largo del tiempo. Elija el puerto en la lista. La curva dice cuándo llega
  la primera ola, cuántas siguen y cuál es la mayor; la primera no siempre es la más alta. Puede sumar la marea prevista
  para ese momento o medir sobre la pleamar media.
</p>
<h3>Inundación</h3>
<p>Si pidió la inundación de una costa, la página resume lo que pasó en tierra:</p>
<ul>
  <li><strong>Área inundada</strong>: la tierra que el agua cubrió en algún momento, en km².</li>
  <li><strong>Profundidad máxima</strong>: la del punto donde el agua fue más honda.</li>
  <li><strong>Alcance desde la orilla</strong>: la distancia entre la orilla y el punto mojado más lejano.</li>
</ul>
<p>
  También dice qué <a href="/docs/modelos#elevacion">modelo de elevación</a> y qué
  <a href="/docs/modelos#inundacion">nivel del mar</a> usó. Si cambia cualquiera de los dos, el mismo sismo da otra
  inundación.
</p>
<p>
  En <strong>Archivos</strong> puede bajar la inundación como GeoTIFF y abrirla en un SIG como QGIS. Cada celda mide un
  segundo de arco, unos 30 metros, y guarda la mayor profundidad del agua en metros. Las celdas que no se inundaron no
  tienen valor.
</p>

<h2>Modelo DHN</h2>
<p>Además del mapa, entrega los documentos del procedimiento de la DHN para descargar:</p>
<table>
  <thead><tr><th>Archivo</th><th>Formato</th></tr></thead>
  <tbody>
    <tr><td>Mapa de altura máxima</td><td>PDF</td></tr>
    <tr><td>Mapa de tiempos de arribo</td><td>PDF</td></tr>
    <tr><td>Mareogramas por puerto</td><td>SVG</td></tr>
  </tbody>
</table>

<div class="note">
  <p>
    Los archivos y mapas se guardan 90 días. Después la página conserva los datos del sismo, los tiempos de llegada y los mareogramas.
    Descargue lo que quiera guardar.
  </p>
</div>

<h2 id="compartir">Compartir una simulación</h2>
<p>
  Una simulación terminada se puede compartir. En su página, la sección <strong>Quién puede verla</strong> ofrece tres opciones:
</p>
<ul>
  <li><strong>Privada</strong>: solo usted la ve. Es la opción inicial.</li>
  <li>
    <strong>Con enlace</strong>: la ve quien tenga el enlace, sin iniciar sesión. No aparece en la
    <a href="/gallery">galería</a> ni en los buscadores.
  </li>
  <li><strong>Pública</strong>: aparece en la galería y en los buscadores.</li>
</ul>
<p>
  Quien la abre ve el sismo, el mapa, la llegada a los puertos y los archivos para descargar. No ve su nombre ni su
  correo. Puede volver a hacerla privada cuando quiera; el enlace deja de funcionar en ese momento.
</p>
