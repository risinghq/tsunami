export interface DocPage {
  href: string;
  title: string;
  /** One line for the guide's index page. */
  summary: string;
}

/** The user guide under /docs, in reading order. The sidebar, the index and the next/previous links read this list. */
export const DOC_SECTIONS: readonly { title: string; pages: readonly DocPage[] }[] = [
  {
    title: "Empezar",
    pages: [
      {
        href: "/docs",
        title: "Qué es Tsunami",
        summary: "Qué calcula, qué no hace y por dónde seguir.",
      },
      {
        href: "/docs/primeros-pasos",
        title: "Primera simulación",
        summary: "Simule el sismo de Pisco 2007 y compárelo con lo medido.",
      },
      {
        href: "/docs/conceptos",
        title: "Conceptos básicos",
        summary: "Magnitud, falla, mareograma y las demás palabras de la guía.",
      },
    ],
  },
  {
    title: "Usar la app",
    pages: [
      {
        href: "/docs/datos-del-sismo",
        title: "Datos del sismo",
        summary: "Los cinco datos que pide el formulario y de dónde sacarlos.",
      },
      {
        href: "/docs/modelos",
        title: "Modelos",
        summary: "Los dos modelos y cuándo conviene cada uno.",
      },
      {
        href: "/docs/resultados",
        title: "Leer los resultados",
        summary: "Horas de llegada, mapas y mareogramas.",
      },
      {
        href: "/docs/sismos",
        title: "Sismos",
        summary: "Los sismos del IGP y su mapa de sacudimiento.",
      },
      {
        href: "/docs/pronosticos",
        title: "Pronósticos",
        summary: "Las simulaciones automáticas de los sismos grandes.",
      },
    ],
  },
  {
    title: "Investigar",
    pages: [
      {
        href: "/docs/teoria",
        title: "El modelo físico",
        summary: "Las fórmulas de la falla, la deformación, la propagación y la marea.",
      },
      {
        href: "/docs/validacion",
        title: "Validación y límites",
        summary: "Cuánto se acerca a lo medido y qué no cubre.",
      },
      {
        href: "/docs/inundacion",
        title: "Cómo se calcula la inundación",
        summary: "Las mallas, las pruebas y lo medido en Pisco y Chimbote.",
      },
      {
        href: "/docs/peligro",
        title: "Peligro a 50 años",
        summary: "Qué tan probable es cada altura de ola en cinco puertos.",
      },
      {
        href: "/docs/reproducir",
        title: "Reproducir y citar",
        summary: "Repita el cálculo en su computadora, con qué datos y cómo citarlo.",
      },
    ],
  },
  {
    title: "Desarrollar",
    pages: [
      {
        href: "/docs/aportar",
        title: "Aportar al proyecto",
        summary: "Las piezas del sistema, el código y cómo sumar un equipo.",
      },
    ],
  },
  {
    title: "Ayuda",
    pages: [
      {
        href: "/docs/preguntas",
        title: "Preguntas frecuentes",
        summary: "Cuentas, tiempos de espera, archivos y errores comunes.",
      },
    ],
  },
];

/** Guide pages that moved, by their old slug. The `[slug]` route sends old links here. */
export const MOVED_DOCS: Readonly<Record<string, string>> = {
  arquitectura: "/docs/aportar",
  limites: "/docs/validacion#limites",
  proceso: "/docs/preguntas#cuanto-tarda-una-simulacion",
};

const PAGES = DOC_SECTIONS.flatMap((section) => section.pages);

/** The page at a path, its section's title, and the pages before and after it in reading order. */
export function docAt(pathname: string): {
  page: DocPage | null;
  section: string | null;
  previous: DocPage | null;
  next: DocPage | null;
} {
  const path = pathname.length > 1 ? pathname.replace(/\/$/u, "") : pathname;
  const index = PAGES.findIndex((page) => page.href === path);
  if (index === -1) return { page: null, section: null, previous: null, next: null };
  const page = PAGES[index];
  return {
    page,
    section: DOC_SECTIONS.find((section) => section.pages.includes(page))?.title ?? null,
    previous: PAGES[index - 1] ?? null,
    next: PAGES[index + 1] ?? null,
  };
}

/** A URL fragment for a heading: lower case, no accents, words joined by hyphens. */
export function headingId(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/gu, "-")
    .replace(/^-|-$/gu, "");
}
