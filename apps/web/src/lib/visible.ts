/**
 * Reports whether `node` is on screen in a shown tab: true once at least
 * `threshold` of it is in view and the tab is visible, false when either stops.
 * Returns the function that stops watching.
 */
export function watchVisible(
  node: Element,
  onChange: (visible: boolean) => void,
  threshold = 0.01,
): () => void {
  let intersecting = false;
  let last: boolean | null = null;
  const report = () => {
    const visible = intersecting && document.visibilityState === "visible";
    if (visible !== last) onChange((last = visible));
  };
  const observer = new IntersectionObserver(
    (entries) => {
      intersecting = entries.some((entry) => entry.isIntersecting);
      report();
    },
    { threshold },
  );
  observer.observe(node);
  document.addEventListener("visibilitychange", report);
  return () => {
    observer.disconnect();
    document.removeEventListener("visibilitychange", report);
  };
}

export function prefersReducedMotion(): boolean {
  return matchMedia("(prefers-reduced-motion: reduce)").matches;
}
