const rawApiUrl = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const API_BASE = import.meta.env.VITE_API_BASE_URL || `${rawApiUrl}/api`;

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
    const msg = data.detail || data.error || (data.errors && data.errors[0]) || `Request failed (${res.status})`;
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

export function previewRoomPool(settings) {
  return apiFetch("/rooms/preview-pool/", {
    method: "POST",
    body: JSON.stringify({ settings }),
  });
}

export function autoCompleteCustomPool(settings) {
  return apiFetch("/rooms/auto-complete-pool/", {
    method: "POST",
    body: JSON.stringify({ settings }),
  });
}

export function createRoom(payload) {
  return apiFetch("/rooms/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchRoom(code) {
  return apiFetch(`/rooms/${code.toUpperCase()}/`);
}

export function joinRoom(code, payload) {
  return apiFetch(`/rooms/${code.toUpperCase()}/join/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchResults(code) {
  return apiFetch(`/auction/${code.toUpperCase()}/results/`);
}

export function saveLineup(code, payload) {
  return apiFetch(`/auction/${code.toUpperCase()}/lineup/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function simulateTournament(code) {
  return apiFetch(`/auction/${code.toUpperCase()}/simulate/`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function rematchRoom(code, sessionToken, settings = null) {
  return apiFetch(`/auction/${code.toUpperCase()}/rematch/`, {
    method: "POST",
    body: JSON.stringify({ session_token: sessionToken, settings }),
  });
}
