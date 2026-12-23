<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Tsunami se compara con el código original de la DHN, con soluciones de referencia y con lo que midieron las boyas y
  los mareógrafos en sismos reales. Al final están los límites que conviene tener presentes al leer un resultado. Las
  pruebas de la inundación tienen <a href="/docs/inundacion">su propia página</a>.
</p>

<h2>Contra el código original</h2>
<p>
  El cálculo de la falla, la deformación y la propagación son traducciones del código Fortran del procedimiento DHN, y
  dan los mismos números. Eso prueba que la traducción es fiel, no que la física sea correcta: por eso hacen falta las
  pruebas siguientes.
</p>
<p>
  La deformación del sismo de Huacho de 1966 se comparó con un cálculo independiente de la UNMSM, hecho con doce fallas
  de 200 por 120 km. La diferencia típica es de 0.34 mm y la mayor, de 17 mm, en un fondo que se mueve hasta 5.4 m.
</p>

<h2>Contra soluciones de referencia</h2>
<ul>
  <li>La deformación reproduce la tabla 2 de Okada (1985).</li>
  <li>La propagación conserva el volumen de agua y mueve una joroba gaussiana con un error menor al 2 %.</li>
</ul>

<h2>Contra las boyas DART</h2>
<p>
  Las boyas DART miden el paso del tsunami en mar abierto, lejos de los efectos de la costa. La tabla compara la altura
  máxima medida con la simulada de dos formas: con una sola falla rectangular, como la del sitio, y con la falla que
  publicó el USGS después de cada sismo, que reparte el deslizamiento en parches.
</p>
<ScrollRegion label="Altura medida y simulada en las boyas DART">
  <table>
    <thead>
      <tr>
        <th>Sismo</th><th>Mw</th><th>Boya</th><th>Medida</th><th>Una falla</th><th>r</th><th>Falla del USGS</th><th>r</th>
      </tr>
    </thead>
    <tbody class="num">
      <tr><td>Pisco 2007</td><td>8.0</td><td>32401</td><td>8 cm</td><td>3 cm</td><td>0.59</td><td>5 cm</td><td>0.79</td></tr>
      <tr><td>Maule 2010</td><td>8.8</td><td>32412</td><td>25 cm</td><td>15 cm</td><td>0.75</td><td>17 cm</td><td>0.87</td></tr>
      <tr><td>Iquique 2014</td><td>8.2</td><td>32401</td><td>25 cm</td><td>36 cm</td><td>0.75</td><td>10 cm</td><td>0.55</td></tr>
      <tr><td>Iquique 2014</td><td>8.2</td><td>32402</td><td>4 cm</td><td>6 cm</td><td>0.48</td><td>5 cm</td><td>0.63</td></tr>
      <tr><td>Illapel 2015</td><td>8.3</td><td>32402</td><td>13 cm</td><td>11 cm</td><td>0.55</td><td>12 cm</td><td>0.66</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  La <strong>r</strong> es la correlación: 1 quiere decir que la curva simulada tiene la misma forma que la medida. Con
  una sola falla va de 0.48 a 0.75, y la altura acierta en orden de magnitud. La falla del USGS acierta más en cuatro de
  las cinco boyas, pero se publica cuando el tsunami ya pasó.
</p>
<h3>Cómo se comparan las curvas</h3>
<ul>
  <li>Se calcula la marea con las horas de antes y después del tsunami, y se resta del registro.</li>
  <li>Se descartan los primeros minutos de la boya, donde aparecen las ondas del sismo y no el tsunami.</li>
  <li>La curva simulada se puede mover hasta diez minutos para buscar el mejor ajuste.</li>
  <li>El fondo del mar es ETOPO 2022, en celdas de 1.8 km.</li>
</ul>

<h2>En los puertos</h2>
<p>
  Para Pisco 2007, el modelo Pronóstico da 0.89 m en el Callao a los 22 minutos; el mareógrafo registró 1.08 m. En Arica
  da 0.20 m contra 0.36 m medidos. En bahías cerradas el error crece: una celda de un kilómetro o más no resuelve la
  forma del puerto.
</p>
<p>
  Talcahuano, en el sismo de Maule de 2010, muestra las dos caras. Con la falla del USGS, la curva simulada tiene casi la
  forma de la medida, con una correlación de 0.90, pero oscila 645 cm contra 183 cm registrados.
</p>

<h3>Lima 1974 y Chimbote 1996</h3>
<p>
  De estos dos sismos no quedan registros digitales, solo las alturas leídas en los mareógrafos de la época. Se
  repitieron con las fallas que publicaron Jiménez y otros y con celdas de 30 metros en el puerto:
</p>
<ScrollRegion label="Altura medida y simulada en Lima 1974 y Chimbote 1996">
  <table>
    <thead><tr><th>Sismo</th><th>Puerto</th><th>Medida</th><th>Simulada</th></tr></thead>
    <tbody class="num">
      <tr><td>Lima 1974</td><td>Callao</td><td>92 cm</td><td>268 cm</td></tr>
      <tr><td>Chimbote 1996</td><td>Chimbote</td><td>110 cm</td><td>74 cm</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  Lima sale casi tres veces más alta, y una malla más fina no lo arregla. Los estudios que se acercan más usan sondajes
  de la Marina que no son públicos.
</p>

<h2>De dónde viene el error</h2>
<ul>
  <li>
    <strong>La falla</strong> pesa más que nada en mar abierto. Importa dónde se deslizó más, y un rectángulo parejo no lo
    sabe.
  </li>
  <li>
    <strong>La malla</strong> pesa más en los puertos. En celdas de pocos metros de profundidad, las ecuaciones lineales
    agrandan la ola de más.
  </li>
  <li>
    <strong>La rotación de la Tierra</strong> casi no pesa. Incluirla en Iquique 2014 cambió las alturas en 1.2 cm como
    máximo, así que el modelo no la usa.
  </li>
</ul>

<div class="note">
  <p>
    <strong>Lea las alturas como un orden de magnitud.</strong> La hora de llegada es la salida más confiable. La altura
    en un puerto puede salir la mitad de la real, o más del triple en una bahía cerrada.
  </p>
</div>

<h2 id="limites">Límites</h2>

<h3>No es una alerta</h3>
<p>
  Los resultados son estimaciones para estudio y planificación. No reemplazan los boletines de la DHN ni las
  indicaciones de las autoridades.
</p>

<h3>Una sola falla rectangular</h3>
<p>
  El sismo se representa con una falla plana y un deslizamiento parejo. Un sismo real rompe en parches desiguales, y la
  ola cerca de la costa puede ser mayor o menor que la calculada.
</p>

<h3>Orientación de la falla</h3>
<p>
  La simulación toma la orientación de una tabla regional, no del sismo mismo. Si el sismo rompió de otra forma, los
  tiempos cambian poco, pero las alturas pueden cambiar bastante.
</p>

<h3>Altura en mar abierto</h3>
<p>
  El mapa de altura máxima da la altura del mar sobre la malla del océano, con celdas de 1.8 km en el modelo Pronóstico
  y de unos 7 km en el DHN. No dice cuánto entra el agua en tierra ni la altura en una playa concreta. La ola crece al
  llegar a aguas poco profundas.
</p>

<h3>Inundación</h3>
<p>
  Solo se calcula si la pide, y solo en las <a href="/docs/modelos#inundacion">costas preparadas</a>. El resultado
  depende mucho de la altura del suelo, y ningún levantamiento en estas costas ha comprobado los modelos de elevación.
  Una celda de 30 metros no ve un muro ni una calle angosta. No use el resultado para trazar rutas de evacuación.
</p>

<h3>Tiempos de llegada</h3>
<p>
  Con el modelo DHN, los tiempos usan el método de la DHN, que corrige la integración con factores empíricos. Con el
  modelo Pronóstico, salen de la simulación. En los dos casos, úselos como guía de minutos, no de segundos.
</p>

<h3>Dominio del modelo</h3>
<p>
  El modelo cubre el océano Pacífico entre las latitudes -60 y 61. Fuera de ese dominio el formulario no acepta el
  sismo.
</p>
