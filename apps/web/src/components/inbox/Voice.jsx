import { useEffect, useRef, useState } from "react";
import { Mic, Pause, Play, Send, Trash2 } from "lucide-react";
import { Ripple } from "../magicui/ripple.jsx";
import { PulsatingButton } from "../magicui/pulsating-button.jsx";
import { cn } from "../../lib/cn.js";

export const fmtDur = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// Stable pseudo-waveform from the message id, so each voice note looks the same every render.
const bars = (seed, n = 34) => {
  let h = 0;
  for (const c of String(seed)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return Array.from({ length: n }, () => { h = (h * 1664525 + 1013904223) >>> 0; return 18 + (h % 82); });
};

export function VoicePlayer({ id, src, duration, mine, onError }) {
  const ref = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [t, setT] = useState(0);
  const [rate, setRate] = useState(1);
  const [actualDuration,setActualDuration]=useState(0);
  const total = duration || actualDuration || 1;
  const pct = Math.min(1, t / total);
  const heights = useRef(bars(id)).current;

  const toggle = () => {
    const a = ref.current;
    if (!a) return;
    if (playing) { a.pause(); return; }
    document.querySelectorAll("audio[data-voice]").forEach((x) => x !== a && x.pause());
    a.play().catch(() => {});
  };
  const seek = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const f = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    if (ref.current) { ref.current.currentTime = f * total; setT(f * total); }
  };
  const cycle = () => { const n = rate === 1 ? 1.5 : rate === 1.5 ? 2 : 1; setRate(n); if (ref.current) ref.current.playbackRate = n; };

  return (
    <div className="flex w-64 items-center gap-3" data-testid="voice-player">
      <audio ref={ref} data-voice src={src} preload="metadata"
        onLoadedMetadata={e=>{if(Number.isFinite(e.currentTarget.duration))setActualDuration(e.currentTarget.duration);}} onError={onError} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => setT(e.currentTarget.currentTime)}
        onEnded={() => { setPlaying(false); setT(0); }} />
      <button onClick={toggle} aria-label={playing ? "Pause voice message" : "Play voice message"} className={cn("grid size-9 shrink-0 place-items-center rounded-full", mine ? "bg-surface-container-lowest" : "bg-surface-container")}>
        {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
      </button>
      <div className="min-w-0 flex-1">
        <div onClick={seek} className="flex h-7 cursor-pointer items-center gap-[2px]" role="slider" aria-valuemin={0} aria-valuemax={Math.round(total)} aria-valuenow={Math.round(t)}>
          {heights.map((h, i) => <span key={i} style={{ height: `${h}%` }} className={cn("w-[3px] rounded-full", i / heights.length <= pct ? "bg-primary" : "bg-outline-variant")} />)}
        </div>
        <p className="mt-0.5 text-[11px] text-on-surface-variant">{fmtDur(playing || t > 0 ? t : total)}</p>
      </div>
      <button onClick={cycle} className="type-label-sm rounded-full border border-card-border bg-surface-container-lowest px-1.5 py-0.5 text-on-surface-variant">{rate}x</button>
    </div>
  );
}

// Records with MediaRecorder. Cancel discards, send returns { blob, duration }.
export function Recorder({ onSend, onCancel, onError }) {
  const [secs, setSecs] = useState(0);
  const rec = useRef(null);
  const stream = useRef(null);
  const chunks = useRef([]);
  const startedAt = useRef(0);
  const discard = useRef(false);
  const timer = useRef(null);

  useEffect(() => {
    let dead = false;
    (async () => {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") { onError("Voice messages need a microphone and a browser that supports recording."); return; }
      try {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (dead) { s.getTracks().forEach((t) => t.stop()); return; }
        stream.current = s;
        const r = new MediaRecorder(s);
        rec.current = r;
        r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
        r.onstop = () => {
          s.getTracks().forEach((t) => t.stop());
          if (discard.current) return;
          const duration = Math.max(1, Math.round((Date.now() - startedAt.current) / 1000));
          onSend({ blob: new Blob(chunks.current, { type: r.mimeType || "audio/webm" }), duration });
        };
        r.start();
        startedAt.current = Date.now();
        timer.current = setInterval(() => setSecs((Date.now() - startedAt.current) / 1000), 200);
      } catch {
        onError("Microphone access was blocked. Allow it in the browser to send voice messages.");
      }
    })();
    return () => { dead = true; clearInterval(timer.current); discard.current = true; try { rec.current?.state === "recording" && rec.current.stop(); } catch { /* ignore */ } stream.current?.getTracks().forEach((t) => t.stop()); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { if (secs >= 120) stop(); }, [secs]); // eslint-disable-line react-hooks/exhaustive-deps
  const stop = () => { clearInterval(timer.current); if (rec.current?.state === "recording") rec.current.stop(); };
  const cancel = () => { discard.current = true; clearInterval(timer.current); try { rec.current?.state === "recording" && rec.current.stop(); } catch { /* ignore */ } onCancel(); };

  return (
    <div className="relative flex flex-1 items-center gap-3 overflow-hidden rounded-full border border-card-border bg-surface-container-low px-3 py-1.5" data-testid="recorder">
      <Ripple mainCircleSize={36} step={26} numCircles={4} mainCircleOpacity={0.3} className="opacity-60" />
      <button onClick={cancel} aria-label="Cancel recording" className="relative z-10 grid size-9 place-items-center rounded-full text-on-surface-variant hover:text-bad"><Trash2 size={18} /></button>
      <span className="relative z-10 size-2 animate-pulse rounded-full bg-bad" />
      <span className="relative z-10 w-12 text-sm tabular-nums" data-testid="rec-timer">{fmtDur(secs)}</span>
      <div className="relative z-10 flex h-6 flex-1 items-center gap-[2px] opacity-70">{Array.from({ length: 36 }, (_, i) => <span key={i} className="w-[3px] animate-pulse rounded-full bg-accent-lime" style={{ height: `${25 + ((i * 37) % 70)}%`, animationDelay: `${(i % 6) * 0.1}s` }} />)}</div>
      <PulsatingButton onClick={stop} aria-label="Send voice message" className="relative z-10 size-10 bg-accent-lime text-on-accent-lime" pulseColor="color-mix(in srgb, var(--ds-color-accent-lime) 33%, transparent)"><Send size={18} /></PulsatingButton>
    </div>
  );
}

export const MicIcon = Mic;
