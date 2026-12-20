<script lang="ts">
  import favicon from "#lib/assets/favicon.svg";
  import CornerArcs from "#lib/components/CornerArcs.svelte";
  import { EVENTS_DOC_URL, REPO_URL } from "#lib/links.js";

  const columns = [
    {
      title: "Producto",
      links: [
        { label: "Sismos", href: "/events" },
        { label: "Documentación", href: "/docs" },
      ],
    },
    {
      title: "Proyecto",
      links: [
        { label: "Repositorio", href: REPO_URL },
        { label: "Validación", href: EVENTS_DOC_URL },
        { label: "Licencia MIT", href: `${REPO_URL}/blob/master/LICENSE` },
      ],
    },
    {
      title: "Fuentes",
      links: [
        { label: "IGP", href: "https://www.igp.gob.pe" },
        { label: "DHN", href: "https://www.dhn.mil.pe" },
        { label: "Boyas DART", href: "https://www.ndbc.noaa.gov/dart/dart.shtml" },
        { label: "ETOPO 2022", href: "https://www.ncei.noaa.gov/products/etopo-global-relief-model" },
        { label: "Modelos de elevación", href: "/docs/modelos#elevacion" },
      ],
    },
  ];
</script>

<footer class="footer column">
  <div class="band top">
    <CornerArcs />
    <div class="gutter grid">
      <div class="brand">
        <a href="/" class="t-label-lg name" aria-label="Tsunami, inicio">
          <img src={favicon} alt="" width="24" height="24" />
          Tsunami
        </a>
        <p class="t-body-sm muted">Tiempos de llegada de tsunami para la costa del Perú.</p>
      </div>
      {#each columns as column (column.title)}
        <nav aria-label={column.title}>
          <p class="t-mono-xs heading">{column.title}</p>
          <ul>
            {#each column.links as link (link.href)}
              {@const external = link.href.startsWith("http")}
              <li>
                <a
                  href={link.href}
                  class="t-body-sm link"
                  target={external ? "_blank" : undefined}
                  rel={external ? "noreferrer" : undefined}
                >
                  {link.label}
                </a>
              </li>
            {/each}
          </ul>
        </nav>
      {/each}
    </div>
  </div>
  <div class="band gutter legal">
    <p class="t-body-sm muted">
      Un proyecto del equipo de investigación de <a href="https://rising.sh" class="credit">rising.sh</a>.
    </p>
    <p class="t-mono-xs muted">MIT · {new Date().getFullYear()}</p>
  </div>
</footer>

<style>
  .grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 32px 24px;
    padding-block: 40px;
  }

  .brand {
    display: flex;
    grid-column: 1 / -1;
    flex-direction: column;
    gap: 12px;
  }

  .name {
    display: inline-flex;
    width: fit-content;
    align-items: center;
    gap: 8px;
  }

  .heading {
    margin-bottom: 12px;
    color: var(--ink-alpha-48);
    text-transform: uppercase;
  }

  ul {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .link {
    color: var(--ink-alpha-72);
    transition: color 0.15s;
  }

  .link:hover {
    color: var(--tide-ink);
  }

  .muted {
    color: var(--ink-alpha-64);
  }

  .credit {
    color: var(--ink);
    text-decoration: underline;
    text-underline-offset: 3px;
    text-decoration-color: var(--ink-alpha-48);
  }

  .credit:hover {
    color: var(--tide-ink);
  }

  .legal {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 24px;
    padding-block: 20px;
  }

  @media (min-width: 768px) {
    .grid {
      grid-template-columns: 2fr repeat(3, minmax(0, 1fr));
      padding-block: 56px;
    }

    .brand {
      grid-column: auto;
      max-width: 280px;
    }
  }
</style>
