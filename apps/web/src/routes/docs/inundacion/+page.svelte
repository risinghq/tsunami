<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Cuando pide la inundación, la ola sigue desde el mar abierto hasta tierra. Esta página explica cómo se calcula y qué
  tan cerca queda de los experimentos, de lo medido en Pisco y Chimbote y de otro programa. Cómo pedirla está en
  <a href="/docs/modelos#inundacion">Modelos</a>.
</p>

<h2>Cuatro mallas, una dentro de otra</h2>
<p>
  Cerca de la orilla hacen falta celdas pequeñas, y usarlas en todo el océano tardaría demasiado. Por eso el cálculo
  usa cuatro mallas. Cada una recibe la ola por sus bordes desde la que la rodea.
</p>
<ScrollRegion label="Mallas de la inundación">
  <table>
    <thead><tr><th>Malla</th><th>Celda</th><th>Qué cubre</th></tr></thead>
    <tbody>
      <tr><td>1</td><td>1′ (1.8 km)</td><td>El sismo y la costa, con mar abierto alrededor</td></tr>
      <tr><td>2</td><td>15″ (460 m)</td><td>Hasta 1.25° alrededor de la zona elegida</td></tr>
      <tr><td>3</td><td>3″ (90 m)</td><td>Hasta 0.3° alrededor</td></tr>
      <tr><td>4</td><td>1″ (30 m)</td><td>La zona elegida</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h2>Las ecuaciones</h2>
<p>
  En el océano la ola es muy baja frente a la profundidad, y bastan ecuaciones lineales. En la orilla eso deja de ser
  cierto. Allí el cálculo usa las ecuaciones no lineales de aguas someras, que permiten que una celda se moje y se
  seque.
</p>
<ul>
  <li>El método es de volúmenes finitos: el agua que sale de una celda entra en la vecina y no se pierde.</li>
  <li>
    El roce con el suelo usa un solo coeficiente de Manning, 0.025, en tierra y en el mar. No distingue calles, arena ni
    cultivos.
  </li>
  <li>
    El terreno que el sismo hunde por debajo del nivel del mar también cuenta como inundado.
  </li>
</ul>

<h2>Contra experimentos</h2>
<p>
  El programa de tsunamis de Estados Unidos (NTHMP) publica pruebas con un error máximo aceptado para cada una: 5 % en
  las soluciones exactas, 10 % en laboratorio y 20 % en sismos reales. El error se mide en la altura a la que sube el
  agua.
</p>
<ScrollRegion label="Resultados en las pruebas del NTHMP">
  <table>
    <thead><tr><th>Prueba</th><th>Error</th><th>Aceptado</th><th>Pasa</th></tr></thead>
    <tbody>
      <tr><td>Ola solitaria en una playa, solución exacta</td><td class="num">menos de 5 %</td><td class="num">5 %</td><td>Sí</td></tr>
      <tr><td>Tanque, olas que no rompen</td><td class="num">6.9 %</td><td class="num">10 %</td><td>Sí</td></tr>
      <tr><td>Tanque, olas que rompen</td><td class="num">10.5 %</td><td class="num">10 %</td><td>Por poco no</td></tr>
      <tr><td>Maqueta del valle de Monai</td><td class="num">7 %</td><td class="num">10 %</td><td>Sí</td></tr>
      <tr><td>Isla cónica</td><td class="num">14 a 24 %</td><td class="num">10 %</td><td>No</td></tr>
      <tr><td>Okushiri 1993, valle de Monai</td><td class="num">37 %</td><td class="num">20 %</td><td>No</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  La isla falla en su lado protegido, donde las dos mitades de la ola se encuentran. Ese efecto depende de la dispersión,
  que el modelo no incluye. En Okushiri el agua subió 31.7 m por un valle muy angosto y el cálculo da 20 m.
</p>

<h2>Contra lo medido en Pisco y Chimbote</h2>
<p>
  Después de los tsunamis de Pisco 2007 y Chimbote 1996, varios equipos midieron hasta qué altura llegó el agua. Estas
  simulaciones usan celdas de 30 metros, el suelo de GLO-30 y las fallas que publicaron Jiménez y otros, con un
  deslizamiento distinto en cada parte.
</p>
<ScrollRegion label="Altura simulada y medida en tierra">
  <table>
    <thead>
      <tr><th>Sismo</th><th>Puntos medidos</th><th>Simulado / medido</th><th>Puntos a menos de 1.5 veces</th></tr>
    </thead>
    <tbody class="num">
      <tr><td>Pisco 2007</td><td>70</td><td>0.87</td><td>59 %</td></tr>
      <tr><td>Chimbote 1996</td><td>38</td><td>1.08</td><td>58 %</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  La tercera columna es la mediana: 1 sería un acierto. Ese valor esconde diferencias grandes entre lugares:
</p>
<ul>
  <li><strong>Paracas</strong> coincide bien: 0.95, con 84 % de sus 38 puntos a menos de 1.5 veces.</li>
  <li><strong>El puerto de Chimbote</strong> también: 1.09, con nueve de sus diez puntos.</li>
  <li><strong>Rancherío</strong> sale bajo: 0.55.</li>
  <li><strong>Las playas del sur de Lima</strong> salen muy bajas: 0.29 en Playa Pulpos.</li>
  <li><strong>Coishco</strong>, al norte de Chimbote, sale alto: 1.79.</li>
</ul>
<p>
  Cambiar el modelo de elevación casi no mueve esos números en Pisco, porque la costa es un desierto sin edificios ni
  árboles. En los lugares bajos, la ola ya llega baja a la orilla.
</p>
<div class="note">
  <p>
    Una simulación del sitio usa una sola falla rectangular, no una falla publicada para ese sismo. Espere un error
    mayor que el de esta tabla.
  </p>
</div>

<h2>Chorrillos</h2>
<p>
  Chorrillos se estudió aparte, con sismos posibles frente a Lima. Estos resultados son de GeoClaw, un programa de
  tsunamis muy usado, con el deslizamiento parejo y el nivel medio del mar.
</p>
<ScrollRegion label="Inundación de Chorrillos según la magnitud">
  <table>
    <thead>
      <tr><th>Mw</th><th>Ola frente a la costa</th><th>Área inundada</th><th>Mayor profundidad</th><th>Alcance</th></tr>
    </thead>
    <tbody class="num">
      <tr><td>8.8</td><td>6.1 m</td><td>0.8 km²</td><td>4.7 m</td><td>0.3 km</td></tr>
      <tr><td>8.9</td><td>6.7 m</td><td>6.6 km²</td><td>8.0 m</td><td>2.0 km</td></tr>
      <tr><td>9.0</td><td>7.3 m</td><td>9.0 km²</td><td>10.0 m</td><td>2.2 km</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  Entre 8.8 y 8.9 el área crece ocho veces. Con 8.8 el agua se detiene al borde de la llanura del sur, que está a poco
  más de 3 metros de altura; con 8.9 la cruza. Unas decenas de centímetros deciden el resultado.
</p>
<p>
  Repartir el deslizamiento en parches pesa tanto como la magnitud. Con el mismo Mw 8.8 y una ola casi igual frente a la
  costa, un reparto intermedio inunda 4.4 km², y uno de los más desfavorables, 12.5 km².
</p>

<h3>Nuestro cálculo frente a GeoClaw</h3>
<p>
  Con el sismo de Mw 8.8, el cálculo del sitio inunda 0.43 km² y GeoClaw 0.80 km². El agua más profunda queda en el mismo
  lugar, al pie de la Costa Verde, con 4.3 y 4.7 metros. En la orilla nuestro nivel del agua sale unos 15 centímetros más
  bajo, y en una llanura tan pareja eso basta para inundar la mitad.
</p>

<h3>Frente a un estudio publicado</h3>
<p>
  Davila y otros (2025) calculan para su sismo mayor hasta 10.1 metros de profundidad y 2.5 km de alcance. Con Mw 9.0
  aquí salen 10.0 metros y 2.2 km, aunque en otro punto: al norte del Morro Solar y no en el sur. Los dos estudios usan
  fallas y suelos distintos, así que la coincidencia no prueba que alguno acierte.
</p>

<h2>Lo que no ve</h2>
<ul>
  <li>Muros, muelles y calles angostas, que caben dentro de una celda de 30 metros.</li>
  <li>La dispersión, que importa en olas cortas y detrás de las islas.</li>
  <li>La subida y bajada de la marea durante la simulación: el nivel queda fijo.</li>
  <li>El efecto de la costa sobre el océano: cada malla alimenta a la siguiente y no recibe nada de ella.</li>
</ul>
<p>
  <strong>No use el resultado para trazar rutas de evacuación.</strong> Para eso están las cartas de inundación de la
  DHN. Los demás límites están en <a href="/docs/validacion#limites">Validación y límites</a>.
</p>

<h2>Fuentes</h2>
<ul>
  <li>
    Pruebas: <span lang="en">NTHMP (2012), Proceedings and results of the 2011 NTHMP model benchmarking workshop.</span>
  </li>
  <li>Fallas: Jiménez et al. (2014) para Pisco; Jiménez, Calvo y Tavera (2015) para Chimbote.</li>
  <li>
    Chorrillos: Davila et al. (2025), <a href="https://doi.org/10.20965/jdr.2025.p0922">doi:10.20965/jdr.2025.p0922</a>.
  </li>
</ul>
