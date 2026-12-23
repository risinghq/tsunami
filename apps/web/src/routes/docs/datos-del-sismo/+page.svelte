<script lang="ts">
  import { POINT_BOUNDS } from "#lib/schema/earthquake.js";
</script>

<p class="lead">
  Una simulación necesita cinco datos del sismo. Los publican el IGP para los sismos del Perú y el USGS para los del
  resto del mundo.
</p>

<table>
  <thead><tr><th>Campo</th><th>Unidad</th><th>Acepta</th></tr></thead>
  <tbody>
    <tr><td>Magnitud</td><td>Mw</td><td>De 6.5 a 9.5</td></tr>
    <tr><td>Profundidad del foco</td><td>km</td><td>De 0 a 700</td></tr>
    <tr><td>Latitud</td><td>grados</td><td>De -60 a 61</td></tr>
    <tr><td>Longitud</td><td>grados</td><td>Solo el océano Pacífico</td></tr>
    <tr><td>Fecha y hora</td><td>UTC</td><td>Cualquier fecha</td></tr>
  </tbody>
</table>

<h2>Magnitud</h2>
<p>
  Use la magnitud de momento (Mw). Los boletines a veces dan otra escala, como ML o mb. Si el boletín trae Mw, use esa.
  Por debajo de 6.5 un sismo rara vez genera un tsunami, y el formulario no lo acepta.
</p>

<h2>Profundidad del foco</h2>
<p>
  La profundidad del hipocentro bajo la superficie, en kilómetros. Un sismo profundo mueve menos el fondo del mar y
  genera una ola menor.
</p>

<h2>Latitud y longitud</h2>
<p>
  Escriba los grados en decimales. El sur y el oeste son negativos: Lima está en -12.05, -77.04. También puede escribir
  la letra: <strong>12.05 S</strong> y <strong>77.04 O</strong> dan lo mismo. Si su fuente da grados y minutos, divida
  los minutos entre 60: 12° 3′ S es -12.05.
</p>
<p>
  El modelo cubre el océano Pacífico. Un epicentro en tierra firme lejos de la costa o en otro océano no se acepta.
</p>

<h2>Fecha y hora</h2>
<p>
  La hora de origen del sismo en UTC, no la hora local. La hora del Perú es UTC menos 5: un sismo a las 18:40 en Lima
  ocurrió a las 23:40 UTC. Tsunami suma a esta hora el tiempo de viaje de la ola para dar la hora de llegada.
</p>

<h2 id="puntos-propios">Puntos propios</h2>
<p>
  Los resultados cubren siempre los puertos con mareógrafo. Si le interesa otro lugar, como una playa o una isla, agregue
  hasta cinco puntos en el formulario con <strong>Agregar punto</strong>. Cada uno lleva un nombre y sus coordenadas.
  Escríbalas o pulse <strong>Elegir en el mapa</strong> y toque el lugar.
</p>
<ul>
  <li>El punto debe estar frente a la costa peruana: latitud de {POINT_BOUNDS.lat.min} a {POINT_BOUNDS.lat.max} y longitud
    de {POINT_BOUNDS.lon.min} a {POINT_BOUNDS.lon.max}, la zona que cubren los puertos.</li>
  <li>El nombre admite hasta 40 caracteres y no puede repetir el de un puerto ni el de otro punto.</li>
  <li>
    Elija un lugar en el mar o en la orilla. Si no hay mar cerca del punto, el modelo Pronóstico no puede leer la ola
    allí y lo lista como <strong>Sin celda de mar cercana</strong>.
  </li>
</ul>
<p>
  Con el modelo Pronóstico, cada punto recibe hora de llegada, altura máxima y mareograma, como un puerto. No trae
  marea, porque no tiene mareógrafo. Con el modelo DHN, el punto recibe solo la hora de llegada.
</p>

<h2>Lo que no se pide</h2>
<p>
  El tamaño de la falla y su deslizamiento salen de la magnitud. La orientación de la falla sale de una tabla de
  mecanismos de la región más cercana al epicentro. Por eso dos sismos con los mismos cinco datos dan el mismo
  resultado.
</p>
