import "@testing-library/jest-dom/vitest";

import { configure } from "@testing-library/react";
import { vi } from "vitest";

// Lazy-loaded pages (maps, charts) can take a moment to import on first use.
configure({ asyncUtilTimeout: 15000 });

// DOM cleanup between tests is automatic (Testing Library + `globals: true`)
// and mocks are reset by `restoreMocks` in vite.config.ts.

// jsdom does not implement scrolling.
window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
Element.prototype.scrollIntoView = vi.fn();
