// The dashboard uses same-origin API routes in production.
// Vite's development proxy forwards relative /api requests to localhost:8000.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export const apiUrl = (path) => `${API_BASE_URL}${path}`;

export const healthUrl = `${API_BASE_URL}/health`;
