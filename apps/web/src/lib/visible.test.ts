import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { prefersReducedMotion, watchVisible } from "./visible";

class FakeObserver {
  static last: FakeObserver;
  observed: Element[] = [];
  disconnected = false;
  constructor(
    readonly callback: (entries: { isIntersecting: boolean }[]) => void,
    readonly options: { threshold: number },
  ) {
    FakeObserver.last = this;
  }
  observe(node: Element) {
    this.observed.push(node);
  }
  disconnect() {
    this.disconnected = true;
  }
  intersect(isIntersecting: boolean) {
    this.callback([{ isIntersecting }]);
  }
}

const events = new EventTarget();
let shown: DocumentVisibilityState = "visible";
const doc = {
  get visibilityState() {
    return shown;
  },
  addEventListener: events.addEventListener.bind(events),
  removeEventListener: events.removeEventListener.bind(events),
  show(state: DocumentVisibilityState) {
    shown = state;
    events.dispatchEvent(new Event("visibilitychange"));
  },
};
const node = {} as Element;

function recorder() {
  const seen: boolean[] = [];
  const record = (visible: boolean) => {
    seen.push(visible);
  };
  return { seen, record };
}

beforeEach(() => {
  shown = "visible";
  vi.stubGlobal("document", doc);
  vi.stubGlobal("IntersectionObserver", FakeObserver);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("watchVisible", () => {
  it("reports true only while the node is in view in a shown tab", () => {
    const { seen, record } = recorder();
    watchVisible(node, record, 0.35);
    const observer = FakeObserver.last;
    expect(observer.observed).toEqual([node]);
    expect(observer.options.threshold).toBe(0.35);

    observer.intersect(false);
    observer.intersect(true);
    doc.show("hidden");
    doc.show("visible");
    observer.intersect(false);
    expect(seen).toEqual([false, true, false, true, false]);
  });

  it("reports a state once, not on every event", () => {
    const { seen, record } = recorder();
    watchVisible(node, record);
    FakeObserver.last.intersect(true);
    FakeObserver.last.intersect(true);
    doc.show("visible");
    expect(seen).toEqual([true]);
  });

  it("stops observing and listening once stopped", () => {
    const { seen, record } = recorder();
    const stop = watchVisible(node, record);
    FakeObserver.last.intersect(true);
    stop();
    doc.show("hidden");
    expect(FakeObserver.last.disconnected).toBe(true);
    expect(seen).toEqual([true]);
  });
});

describe("prefersReducedMotion", () => {
  it("reads the reduced-motion media query", () => {
    const queries: string[] = [];
    const matchMedia = (query: string) => {
      queries.push(query);
      return { matches: true };
    };
    vi.stubGlobal("matchMedia", matchMedia);
    expect(prefersReducedMotion()).toBe(true);
    expect(queries).toEqual(["(prefers-reduced-motion: reduce)"]);
  });
});
