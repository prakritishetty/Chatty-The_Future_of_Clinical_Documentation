import { useCallback, useEffect, useRef, useState } from 'react';
import { CloudOff, Keyboard, Loader2, Mic, Square } from 'lucide-react';
import { api, errorText, formData } from '../api';
import { useOnline } from '../hooks';
import { flushQueue, offline, uploadRecording } from '../lib/offline';
import type { Draft } from '../types';
import { useToast } from './Toast';

const MAX_SECONDS = 600;

function pickMime() {
  for (const m of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) return m;
  }
  return '';
}

export function Recorder({
  patientId,
  language,
  onDraft,
  compact,
}: {
  patientId: string | null;
  language: string;
  onDraft: (d: Draft) => void;
  compact?: boolean;
}) {
  const notify = useToast();
  const online = useOnline();
  const [state, setState] = useState<'idle' | 'recording' | 'sending'>('idle');
  const [seconds, setSeconds] = useState(0);
  const [queued, setQueued] = useState(0);
  const [typing, setTyping] = useState(false);
  const [text, setText] = useState('');
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number>(0);
  const timerRef = useRef<number>(0);

  useEffect(() => {
    offline.recordings.count().then(setQueued);
  }, []);

  useEffect(() => {
    if (!online || !queued) return;
    flushQueue().then((n) => {
      if (n) notify(`${n} recording${n > 1 ? 's' : ''} made offline ${n > 1 ? 'are' : 'is'} now in your drafts`, 'success');
      offline.recordings.count().then(setQueued);
    });
  }, [online, queued, notify]);

  const cleanup = useCallback(() => {
    cancelAnimationFrame(rafRef.current);
    window.clearInterval(timerRef.current);
    streamRef.current?.getTracks().forEach((t) => t.stop());
    ctxRef.current?.close().catch(() => {});
    streamRef.current = null;
    ctxRef.current = null;
  }, []);

  useEffect(() => cleanup, [cleanup]);

  const draw = (analyser: AnalyserNode) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const g = canvas.getContext('2d');
    if (!g) return;
    const data = new Uint8Array(analyser.frequencyBinCount);
    const bars = 36;
    const tick = () => {
      analyser.getByteFrequencyData(data);
      const { width, height } = canvas;
      g.clearRect(0, 0, width, height);
      const step = Math.floor(data.length / bars / 1.6);
      const bw = width / bars;
      for (let i = 0; i < bars; i++) {
        const v = data[i * step + 2] / 255;
        const h = Math.max(4, v * height * 0.9);
        const x = i * bw + bw * 0.2;
        const grad = g.createLinearGradient(0, (height - h) / 2, 0, (height + h) / 2);
        grad.addColorStop(0, '#d9b874');
        grad.addColorStop(1, '#a9853f');
        g.fillStyle = grad;
        g.beginPath();
        g.roundRect(x, (height - h) / 2, bw * 0.6, h, 3);
        g.fill();
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    tick();
  };

  const send = async (blob: Blob, mime: string) => {
    if (!navigator.onLine) {
      await offline.recordings.add({ blob, mime, patientId, language, createdAt: Date.now() });
      setQueued((q) => q + 1);
      notify('No internet: saved on this phone. It will upload by itself when you are back online.', 'gold');
      setState('idle');
      return;
    }
    setState('sending');
    try {
      onDraft(await uploadRecording(blob, mime, patientId, language));
    } catch (e) {
      await offline.recordings.add({ blob, mime, patientId, language, createdAt: Date.now() });
      setQueued((q) => q + 1);
      notify(`${errorText(e)} Saved on this phone for now.`, 'error');
    } finally {
      setState('idle');
    }
  };

  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      streamRef.current = stream;
      const mime = pickMime();
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunksRef.current = [];
      rec.ondataavailable = (e) => e.data.size && chunksRef.current.push(e.data);
      rec.onstop = () => {
        const type = rec.mimeType || mime || 'audio/webm';
        cleanup();
        send(new Blob(chunksRef.current, { type }), type);
      };
      recorderRef.current = rec;
      rec.start(1000);
      const ctx = new AudioContext();
      ctxRef.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      ctx.createMediaStreamSource(stream).connect(analyser);
      setSeconds(0);
      setState('recording');
      navigator.vibrate?.(25);
      requestAnimationFrame(() => draw(analyser));
      timerRef.current = window.setInterval(() => {
        setSeconds((s) => {
          if (s + 1 >= MAX_SECONDS) recorderRef.current?.stop();
          return s + 1;
        });
      }, 1000);
    } catch {
      notify('Microphone is blocked. Allow it in the browser (needs https or localhost).', 'error');
    }
  };

  const stop = () => {
    navigator.vibrate?.([15, 40, 15]);
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
  };

  const submitText = async () => {
    if (!text.trim()) return;
    setState('sending');
    try {
      onDraft(await api.post<Draft>('/voice', formData({ text, patient_id: patientId, language })));
      setText('');
      setTyping(false);
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setState('idle');
    }
  };

  const mmss = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

  return (
    <div className={`recorder ${compact ? 'recorder-compact' : ''}`} data-state={state}>
      <div className="recorder-stage">
        {state === 'recording' ? (
          <canvas ref={canvasRef} width={360} height={84} className="wave" />
        ) : state === 'sending' ? (
          <p className="recorder-hint">
            <Loader2 size={16} className="spin" /> Listening back and writing it up…
          </p>
        ) : (
          <p className="recorder-hint">
            Speak naturally: who, what you found, what you did, medicines, fees and when they should come back.
          </p>
        )}
      </div>
      <button
        className="mic"
        data-recording={state === 'recording'}
        disabled={state === 'sending'}
        onClick={state === 'recording' ? stop : start}
        aria-label={state === 'recording' ? 'Stop recording' : 'Start recording'}
      >
        {state === 'recording' ? <Square size={30} fill="currentColor" /> : <Mic size={34} />}
      </button>
      <div className="recorder-meta">
        {state === 'recording' ? <span className="rec-time">{mmss}</span> : <span className="muted">Tap to dictate</span>}
        {!online && (
          <span className="badge badge-gold">
            <CloudOff size={12} /> offline
          </span>
        )}
        {queued > 0 && <span className="badge badge-gold">{queued} waiting to upload</span>}
        <button className="btn btn-ghost btn-sm" onClick={() => setTyping((t) => !t)}>
          <Keyboard size={14} /> Type instead
        </button>
      </div>
      {typing && (
        <div className="typed">
          <textarea
            className="textarea"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g. Ramesh, pain in 46, deep caries, access opening done, amoxicillin 500 tds 5 days, quoted 6000 collected 1500, review in 1 week"
          />
          <button className="btn btn-primary" disabled={!text.trim() || state === 'sending'} onClick={submitText}>
            Structure this note
          </button>
        </div>
      )}
    </div>
  );
}
