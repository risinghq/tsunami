export interface DocPage {
  href: string;
  title: string;
}

/** The user guide under /docs, in reading order. The sidebar and the next/previous links read this list. */
export const DOC_SECTIONS: readonly { title: string; pages: readonly DocPage[] }[] = [
  {
    title: "Empezar",
    pages: [
      { href: "/docs", title: "Qué es Tsunami" },
      { href: "/docs/primeros-pasos", title: "Primera simulación" },
    ],
  },
  {
    title: "Simulaciones",
    pages: [
      { href: "/docs/datos-del-sismo", title: "Datos del sismo" },
      { href: "/docs/modelos", title: "Modelos" },
      { href: "/docs/resultados", title: "Leer los resultados" },
    ],
  },
  {
    title: "Cómo funciona",
    pages: [
      { href: "/docs/teoria", title: "El modelo físico" },
      { href: "/docs/proceso", title: "Qué pasa al simular" },
      { href: "/docs/validacion", title: "Validación" },
      { href: "/docs/arquitectura", title: "Arquitectura" },
    ],
  },
  {
    title: "Páginas públicas",
    pages: [
      { href: "/docs/sismos", title: "Sismos" },
      { href: "/docs/pronosticos", title: "Pronósticos" },
    ],
  },
  {
    title: "Referencia",
    pages: [
      { href: "/docs/limites", title: "Límites del cálculo" },
      { href: "/docs/preguntas", title: "Preguntas frecuentes" },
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
