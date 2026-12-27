const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";

export async function apiFetch(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.detail || data.error || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

export function fetchPlayers(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== "" && v !== null && v !== undefined) {
      qs.set(k, String(v));
    }
  });
  const query = qs.toString();
  return apiFetch(`/players/${query ? `?${query}` : ""}`);
}

export function fetchPlayerDetail(id) {
  return apiFetch(`/players/${id}/`);
}

export function fetchPlayerMeta() {
  return apiFetch("/players/meta/");
}
