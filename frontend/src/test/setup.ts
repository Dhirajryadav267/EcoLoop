import "@testing-library/jest-dom/vitest";

import { vi } from "vitest";

// DOM cleanup between tests is automatic (Testing Library + `globals: true`)
// and mocks are reset by `restoreMocks` in vite.config.ts.

// jsdom does not implement scrolling.
window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
Element.prototype.scrollIntoView = vi.fn();
