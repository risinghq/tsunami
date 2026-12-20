<script lang="ts">
  import ScrollRegion from "#lib/components/ScrollRegion.svelte";
</script>

<p class="lead">
  Un modelo se prueba contra lo que pasó. Tsunami se compara con el código original de la DHN, con soluciones de
  referencia y con lo que midieron las boyas en cuatro sismos reales.
</p>

<h2>Contra el código original</h2>
<p>
  El cálculo de la falla, la deformación y la propagación son traducciones del código Fortran del procedimiento DHN, y
  dan los mismos números. Eso prueba que la traducción es fiel, no que la física sea correcta: por eso hacen falta las
  pruebas siguientes.
</p>
<p>
  La deformación del sismo de Huacho de 1966 se comparó con un cálculo independiente de la UNMSM: la diferencia media
  es de 0.34 mm y la mayor, de 17 mm.
</p>

<h2>Contra soluciones de referencia</h2>
<ul>
  <li>La deformación reproduce la tabla 2 de Okada (1985).</li>
  <li>La propagación conserva el volumen de agua y mueve una joroba gaussiana con un error menor al 2 %.</li>
</ul>

<h2>Contra las boyas DART</h2>
<p>
  Las boyas DART miden el paso del tsunami en mar abierto, lejos de los efectos de la costa. La tabla compara la altura
  máxima medida con la simulada usando la falla única que corre el sitio.
</p>
<ScrollRegion label="Altura medida y simulada en las boyas DART">
  <table>
    <thead><tr><th>Sismo</th><th>Mw</th><th>Boya</th><th>Medida</th><th>Simulada</th></tr></thead>
    <tbody class="num">
      <tr><td>Pisco 2007</td><td>8.0</td><td>32401</td><td>8 cm</td><td>3 cm</td></tr>
      <tr><td>Maule 2010</td><td>8.8</td><td>32412</td><td>25 cm</td><td>15 cm</td></tr>
      <tr><td>Iquique 2014</td><td>8.2</td><td>32401</td><td>25 cm</td><td>36 cm</td></tr>
      <tr><td>Iquique 2014</td><td>8.2</td><td>32402</td><td>4 cm</td><td>6 cm</td></tr>
      <tr><td>Illapel 2015</td><td>8.3</td><td>32402</td><td>13 cm</td><td>11 cm</td></tr>
    </tbody>
  </table>
</ScrollRegion>
<p>
  La forma de la señal coincide bien (correlación de 0.48 a 0.75), y la altura acierta en orden de magnitud. Con el
  tensor de momento del USGS en lugar del rectángulo, Pisco 2007 sube a 5 cm.
</p>

<h2>En los puertos</h2>
<p>
  Para Pisco 2007, el modelo Pronóstico da 0.89 m en el Callao a los 22 minutos; el mareógrafo registró 1.08 m. En Arica
  da 0.20 m contra 0.36 m medidos. En bahías cerradas el error crece: una celda de un kilómetro o más no resuelve la
  forma del puerto.
</p>

<div class="note">
  <p>
    <strong>Lea las alturas como un orden de magnitud.</strong> La hora de llegada es la salida más confiable. La altura
    en un puerto puede quedar corta o pasarse por un factor de dos.
  </p>
</div>
