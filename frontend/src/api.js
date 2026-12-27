// Set VITE_API_BASE_URL to call a backend on another origin. When it is
// empty (development), requests stay relative and the Vite dev server
// proxies /api to localhost:8000.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export const apiUrl = (path) => `${API_BASE_URL}${path}`;

export const healthUrl = `${API_BASE_URL || "http://localhost:8000"}/health`;
