<script lang="ts">
  import FaultFigure from "#lib/components/docs/FaultFigure.svelte";
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Un tsunami de origen sísmico nace cuando una falla bajo el mar levanta el fondo y la columna de agua encima. Tsunami
  calcula esa deformación, la deja viajar por el Pacífico y mide cuándo y con qué altura llega a cada puerto.
</p>

<h2>1. La falla</h2>
<p>
  Con la magnitud Mw, la profundidad y el epicentro, el modelo dibuja una sola falla rectangular. Su largo y su ancho
  salen de relaciones empíricas entre magnitud y tamaño de ruptura (Papazachos y otros, 2004). El momento sísmico sale
  de la magnitud (Hanks y Kanamori), y el deslizamiento medio reparte ese momento sobre el área de la falla.
</p>
<pre>L  = 10^(0.55·Mw − 2.19)   km
W  = 10^(0.31·Mw − 0.63)   km
M0 = 10^(1.5·Mw + 9.1)     N·m
D  = M0 / (μ · L · W)
μ  = 4.0 × 10¹⁰ Pa</pre>
<p>
  Desde Mw 8.5 las relaciones publicadas difieren bastante, y la altura en la costa cambia entre 40 % y 80 % según cuál
  se use. Por eso el modelo Pronóstico calcula también la falla más ancha de Strasser y otros (2010), con menos
  deslizamiento, y da la altura de cada estación como un rango. Los mapas y los mareogramas salen de la primera falla.
</p>
<p>
  El rumbo y el buzamiento se toman del mecanismo focal registrado más cercano al epicentro, en un catálogo del Global
  CMT. El ángulo de deslizamiento es 90°: una falla inversa pura, como las de subducción frente al Perú. En los
  pronósticos automáticos se usa el tensor de momento que publica el USGS cuando existe.
</p>

<h2>2. La deformación del fondo</h2>
<p>
  La solución de Okada (1985) da el desplazamiento vertical del fondo marino que produce la falla en un medio elástico.
  Se supone que el agua copia ese desplazamiento al instante: la superficie del mar arranca con la misma forma que el
  fondo, una zona levantada y otra hundida.
</p>
<p>
  Cambie la falla y vea qué hace el fondo. Una falla más profunda lo mueve menos y en una zona más ancha. Con un
  punto más de magnitud la falla es unas 3.5 veces más larga y se desliza unas 4 veces más.
</p>
<FaultFigure />

<h2>3. La propagación</h2>
<p>
  La ola se mueve con las ecuaciones lineales de aguas someras sobre la esfera. Un tsunami es mucho más largo que el
  mar es profundo, así que su velocidad depende solo de la profundidad:
</p>
<pre>c = √(g · h)</pre>
<p>
  A 4 000 m de profundidad eso son unos 710 km/h; cerca de la costa, a 50 m, unos 80 km/h. Por eso la ola se frena y
  crece al llegar a la plataforma. El esquema numérico es TUNAMI-F1, la forma esférica de TUNAMI-N1, un salto de rana sobre una grilla escalonada. La
  costa refleja la ola y los bordes de la grilla la dejan salir.
</p>
<ScrollRegion label="Grilla y tiempo de los modelos DHN y Pronóstico">
  <table>
    <thead><tr><th></th><th>DHN</th><th>Pronóstico</th></tr></thead>
    <tbody>
      <tr><td>Grilla</td><td class="num">2 461 × 2 056 celdas, 4′ (≈ 7.4 km)</td><td>Hasta 2.5 millones de celdas, 1′ a 4′</td></tr>
      <tr><td>Paso de tiempo</td><td class="num">3 s</td><td>Según la grilla</td></tr>
      <tr><td>Tiempo simulado</td><td class="num">≈ 28 h</td><td>Hasta el puerto más lejano, más 3 h</td></tr>
      <tr><td>Batimetría</td><td>La grilla del procedimiento DHN</td><td>ETOPO 2022 a 1′</td></tr>
    </tbody>
  </table>
</ScrollRegion>

<h2>4. La hora de llegada</h2>
<p>Tsunami da la hora de llegada por tres caminos, según dónde la vea:</p>
<ul>
  <li>
    <strong>La estimación de la página de inicio</strong> usa el método empírico de la DHN. Para puertos a más de 750
    km toma una velocidad media de 790 km/h; para puertos cercanos integra √(g·h) a lo largo del camino, y si el
    resultado pasa de 1.4 horas lo reemplaza por una velocidad media de unos 700 km/h. Si el epicentro está al norte del
    ecuador o al sur de los 19° S, usa 700 km/h para los puertos cercanos. Es instantánea y es la que entrega la línea de
    comandos.
  </li>
  <li>
    <strong>El mapa de tiempos de arribo del modelo DHN</strong> recorre la grilla batimétrica con el algoritmo de
    Dijkstra, como el programa TTT de la NOAA: busca el camino más rápido desde el epicentro hasta cada celda.
  </li>
  <li>
    <strong>El modelo Pronóstico</strong> registra el primer instante en que el agua sube 1 cm en cada celda de la
    simulación.
  </li>
</ul>

<h2>5. La marea</h2>
<p>
  La simulación parte de un mar en calma, así que sus curvas muestran solo la ola. La marea se calcula aparte, para cada
  estación, y se suma. Sale de un ajuste al registro de su mareógrafo con hasta nueve componentes: M2, K1, S2, O1, N2,
  P1, K2, Q1 y M4.
</p>
<p>
  El ajuste deja un error típico de 6 a 18 cm, por el viento, la presión y otras causas que la marea no explica. La
  pleamar media es el promedio de las mareas altas de 18.6 años.
</p>

<h2>Reglas heredadas del modelo DHN</h2>
<p>El modelo DHN conserva algunas reglas fijas del código original, para dar los mismos números:</p>
<ul>
  <li>Si el borde superior de la falla quedaría por encima del fondo del mar, se coloca a 5 km de profundidad.</li>
  <li>Donde el fondo se movería 20 m o más, el valor pasa a cero.</li>
  <li>El mar con menos de 10 m de profundidad se calcula como si tuviera 10 m.</li>
  <li>
    El mapa de altura máxima en PDF se ajusta para que su valor más alto sea 12 m. Compare con él las zonas entre sí y no
    lea alturas en metros.
  </li>
</ul>

<h2>Lo que el modelo no incluye</h2>
<p>En el océano, el cálculo deja fuera:</p>
<ul>
  <li>La llegada a tierra: se detiene en la costa.</li>
  <li>Los términos no lineales, que importan en aguas poco profundas.</li>
  <li>Las grillas finas en bahías y puertos: una celda de varios kilómetros no ve un muelle.</li>
</ul>
<p>
  La <a href="/docs/modelos#inundacion">inundación de una costa</a> sí incluye las tres cosas, en el tramo que elija.
  <a href="/docs/inundacion">Cómo se calcula la inundación</a> da el detalle.
</p>
<p>Ninguna simulación incluye:</p>
<ul>
  <li>La dispersión, que importa en olas cortas.</li>
  <li>Una ruptura con deslizamiento variable: la falla es un rectángulo uniforme.</li>
</ul>
<p>
  <a href="/docs/validacion">Validación y límites</a> compara estas fórmulas con lo medido. Para hacer el mismo cálculo
  en su computadora, vea <a href="/docs/reproducir">Reproducir y citar</a>.
</p>
