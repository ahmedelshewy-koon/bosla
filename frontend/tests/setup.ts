import '@testing-library/jest-dom';

// jsdom does not implement ResizeObserver — needed by recharts'
// ResponsiveContainer (used throughout the charts components).
if (!('ResizeObserver' in window)) {
  class MockResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  // @ts-expect-error - minimal stand-in, not a full ResizeObserver
  window.ResizeObserver = MockResizeObserver;
}

// jsdom does not implement matchMedia — needed by KpiCard's reduced-motion
// check (and anything else querying prefers-* media features in tests).
if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList;
}
