import { useCallback, useRef, useState } from "react";

export function useSound(defaultEnabled = true) {
  const [muted, setMuted] = useState(!defaultEnabled);
  const ctxRef = useRef(null);

  const getCtx = () => {
    if (!ctxRef.current) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) ctxRef.current = new AudioCtx();
    }
    return ctxRef.current;
  };

  const playBeep = useCallback(
    (freq = 880, duration = 0.1, type = "sine") => {
      if (muted) return;
      try {
        const ctx = getCtx();
        if (!ctx) return;
        if (ctx.state === "suspended") ctx.resume();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, ctx.currentTime);
        gain.gain.setValueAtTime(0.08, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + duration);
      } catch {
        // ignore audio policy errors
      }
    },
    [muted]
  );

  const playTick = useCallback(() => playBeep(920, 0.08, "triangle"), [playBeep]);
  const playSold = useCallback(() => {
    playBeep(523, 0.12, "sine");
    setTimeout(() => playBeep(659, 0.18, "sine"), 110);
  }, [playBeep]);

  return { muted, setMuted, playTick, playSold };
}
