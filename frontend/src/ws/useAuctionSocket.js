import { useCallback, useEffect, useRef, useState } from "react";

const rawWsUrl = (import.meta.env.VITE_WS_URL || "ws://localhost:8000").replace(/\/$/, "");
const WS_BASE = import.meta.env.VITE_WS_BASE_URL || `${rawWsUrl}/ws`;

export function getStoredToken(code) {
  return localStorage.getItem(`auction_token_${code.toUpperCase()}`) || "";
}

export function setStoredToken(code, token) {
  if (token) {
    localStorage.setItem(`auction_token_${code.toUpperCase()}`, token);
  }
}

export function useAuctionSocket(code, { spectator = false, onEvent } = {}) {
  const [connected, setConnected] = useState(false);
  const [clockOffsetMs, setClockOffsetMs] = useState(0);
  const wsRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const retryRef = useRef(0);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  const send = useCallback((payload) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }, []);

  useEffect(() => {
    if (!code) return;
    let unmounted = false;

    function connect() {
      if (unmounted) return;
      const ws = new WebSocket(`${WS_BASE}/rooms/${code.toUpperCase()}/`);
      wsRef.current = ws;

      ws.onopen = () => {
        retryRef.current = 0;
        setConnected(true);
        const token = getStoredToken(code);
        ws.send(JSON.stringify({ type: "auth", session_token: token, spectator }));
        ws.send(JSON.stringify({ type: "ping", client_time: Date.now() }));
      };

      ws.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data);
          if (data.type === "pong" && data.server_time && data.client_time) {
            const rtt = Date.now() - data.client_time;
            const serverMs = new Date(data.server_time).getTime();
            setClockOffsetMs(serverMs + rtt / 2 - Date.now());
            return;
          }
          if (data.server_time) {
            const serverMs = new Date(data.server_time).getTime();
            setClockOffsetMs(serverMs - Date.now());
          }
          onEventRef.current?.(data);
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (unmounted) return;
        const delay = Math.min(5000, 500 * Math.pow(1.5, retryRef.current));
        retryRef.current += 1;
        reconnectTimerRef.current = setTimeout(connect, delay);
      };
    }

    connect();
    const pingInterval = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "ping", client_time: Date.now() }));
      }
    }, 20000);

    return () => {
      unmounted = true;
      clearInterval(pingInterval);
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [code, spectator]);

  return { connected, clockOffsetMs, send };
}
