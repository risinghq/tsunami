<script lang="ts">
  import { REPO_URL } from "#lib/links.js";
</script>

<!-- IGP's permission to republish covers derived values cited on every page with a link to ACELDAT
     (docs/quakes.md, "Data use"). -->
<p class="source t-body-sm">
  Fuente: registros de la Red Acelerográfica Nacional del
  <a href="https://www.igp.gob.pe/servicios/aceldat-peru/" rel="external">Instituto Geofísico del Perú (IGP), ACELDAT</a>.
  Los mapas y valores son derivados por Tsunami, no son reportes oficiales del IGP. El
  <a href={REPO_URL} rel="external">código del cálculo</a> es público.
</p>

<style>
  .source {
    padding: 24px 16px;
    border-top: 1px solid var(--border-faint);
    color: var(--ink-alpha-64);
  }

  a {
    color: var(--ink);
    text-decoration: underline;
    text-underline-offset: 3px;
  }
</style>
