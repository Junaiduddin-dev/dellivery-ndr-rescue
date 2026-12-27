// Requests stay on the dashboard's own origin. The dashboard server
// (server/app.js) checks the session and forwards them to the backend.
export async function apiFetch(path, options) {
  const response = await fetch(path, options);
  if (response.status === 401) window.location.assign("/login");
  return response;
}

export const healthUrl = "/health";
