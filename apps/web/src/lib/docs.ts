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
        summary: "Qué calcula, para quién es y qué no hace.",
      },
      {
        href: "/docs/primeros-pasos",
        title: "Primera simulación",
        summary: "De crear la cuenta a leer el primer resultado.",
      },
    ],
  },
  {
    title: "Simulaciones",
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
    ],
  },
  {
    title: "Cómo funciona",
    pages: [
      {
        href: "/docs/teoria",
        title: "El modelo físico",
        summary: "De la falla bajo el mar a la ola en la costa.",
      },
      {
        href: "/docs/proceso",
        title: "Qué pasa al simular",
        summary: "La cola, el equipo de cálculo y cada etapa.",
      },
      {
        href: "/docs/validacion",
        title: "Validación",
        summary: "La comparación con la DHN y con boyas en sismos reales.",
      },
      {
        href: "/docs/arquitectura",
        title: "Arquitectura",
        summary: "Las piezas del sistema y cómo aportar un equipo.",
      },
    ],
  },
  {
    title: "Páginas públicas",
    pages: [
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
    title: "Referencia",
    pages: [
      {
        href: "/docs/limites",
        title: "Límites del cálculo",
        summary: "Lo que el modelo no cubre.",
      },
      {
        href: "/docs/preguntas",
        title: "Preguntas frecuentes",
        summary: "Respuestas cortas a dudas comunes.",
      },
    ],
  },
];

const PAGES = DOC_SECTIONS.flatMap((section) => section.pages);

/** The page at a path, with the pages before and after it in reading order. */
export function docAt(pathname: string): {
  page: DocPage | null;
  previous: DocPage | null;
  next: DocPage | null;
} {
  const path = pathname.length > 1 ? pathname.replace(/\/$/u, "") : pathname;
  const index = PAGES.findIndex((page) => page.href === path);
  if (index === -1) return { page: null, previous: null, next: null };
  return { page: PAGES[index], previous: PAGES[index - 1] ?? null, next: PAGES[index + 1] ?? null };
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
