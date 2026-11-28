import { useRef, useState } from 'react';
import type { PointerEvent as RPointerEvent, WheelEvent as RWheelEvent } from 'react';
import { Columns2, Contrast, Download, RotateCw, SunMedium, X, ZoomIn, ZoomOut } from 'lucide-react';
import type { Doc } from '../types';
import { day } from '../lib/format';

interface View {
  scale: number;
  x: number;
  y: number;
}

function Pane({ doc, view, filter, onView }: { doc: Doc; view: View; filter: string; onView: (v: View) => void }) {
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const last = useRef<{ dist: number; view: View } | null>(null);

  const down = (e: RPointerEvent) => {
    (e.target as Element).setPointerCapture(e.pointerId);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    last.current = null;
  };
  const move = (e: RPointerEvent) => {
    const prev = pointers.current.get(e.pointerId);
    if (!prev) return;
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const pts = [...pointers.current.values()];
    if (pts.length === 2) {
      const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
      if (!last.current) last.current = { dist, view };
      const scale = Math.min(12, Math.max(0.5, last.current.view.scale * (dist / last.current.dist)));
      onView({ ...view, scale });
    } else {
      onView({ ...view, x: view.x + (e.clientX - prev.x), y: view.y + (e.clientY - prev.y) });
    }
  };
  const up = (e: RPointerEvent) => {
    pointers.current.delete(e.pointerId);
    last.current = null;
  };
  const wheel = (e: RWheelEvent) => {
    const scale = Math.min(12, Math.max(0.5, view.scale * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
    onView({ ...view, scale });
  };

  return (
    <div className="viewer-pane" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onWheel={wheel}>
      <img
        src={doc.url}
        alt={doc.title}
        draggable={false}
        style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`, filter }}
      />
      <span className="viewer-caption">
        {doc.subtype || doc.kind} {doc.teeth.length ? `· tooth ${doc.teeth.join(', ')}` : ''} · {day(doc.taken_on || doc.created_at)}
      </span>
    </div>
  );
}

export function ImageViewer({ doc, others, onClose }: { doc: Doc; others: Doc[]; onClose: () => void }) {
  const [view, setView] = useState<View>({ scale: 1, x: 0, y: 0 });
  const [brightness, setBrightness] = useState(1);
  const [contrast, setContrast] = useState(1);
  const [invert, setInvert] = useState(false);
  const [compare, setCompare] = useState<Doc | null>(null);
  const [picking, setPicking] = useState(false);
  const filter = `brightness(${brightness}) contrast(${contrast}) invert(${invert ? 1 : 0})`;
  const candidates = others
    .filter((d) => d.id !== doc.id && d.mime.startsWith('image/'))
    .sort((a, b) => overlap(b, doc) - overlap(a, doc));

  return (
    <div className="viewer" role="dialog" aria-modal="true">
      <div className="viewer-bar">
        <strong>{doc.title}</strong>
        <div className="viewer-tools">
          <button className="icon-btn dark" onClick={() => setView((v) => ({ ...v, scale: Math.min(12, v.scale * 1.25) }))} aria-label="Zoom in">
            <ZoomIn size={18} />
          </button>
          <button className="icon-btn dark" onClick={() => setView((v) => ({ ...v, scale: Math.max(0.5, v.scale / 1.25) }))} aria-label="Zoom out">
            <ZoomOut size={18} />
          </button>
          <button className="icon-btn dark" onClick={() => { setView({ scale: 1, x: 0, y: 0 }); setBrightness(1); setContrast(1); setInvert(false); }} aria-label="Reset">
            <RotateCw size={18} />
          </button>
          <label className="slider" title="Brightness">
            <SunMedium size={16} />
            <input type="range" min={0.4} max={2} step={0.05} value={brightness} onChange={(e) => setBrightness(+e.target.value)} />
          </label>
          <label className="slider" title="Contrast">
            <Contrast size={16} />
            <input type="range" min={0.5} max={3} step={0.05} value={contrast} onChange={(e) => setContrast(+e.target.value)} />
          </label>
          <button className="btn btn-dark btn-sm" data-active={invert} onClick={() => setInvert((i) => !i)}>
            Invert
          </button>
          <button className="btn btn-dark btn-sm" data-active={!!compare} onClick={() => (compare ? setCompare(null) : setPicking(true))} disabled={!candidates.length}>
            <Columns2 size={15} /> Compare
          </button>
          <a className="icon-btn dark" href={`${doc.url}?download=true`} aria-label="Download">
            <Download size={18} />
          </a>
          <button className="icon-btn dark" onClick={onClose} aria-label="Close">
            <X size={20} />
          </button>
        </div>
      </div>
      {picking && (
        <div className="viewer-picker">
          <p>Compare with:</p>
          <div className="thumb-strip">
            {candidates.map((d) => (
              <button key={d.id} onClick={() => { setCompare(d); setPicking(false); }}>
                {d.thumb_url && <img src={d.thumb_url} alt="" />}
                <span>{d.subtype || d.kind} · {day(d.taken_on || d.created_at, { month: 'short', year: '2-digit' })}</span>
              </button>
            ))}
          </div>
          <button className="btn btn-dark btn-sm" onClick={() => setPicking(false)}>Cancel</button>
        </div>
      )}
      <div className={`viewer-stage ${compare ? 'split' : ''}`}>
        {compare && <Pane doc={compare} view={view} filter={filter} onView={setView} />}
        <Pane doc={doc} view={view} filter={filter} onView={setView} />
      </div>
    </div>
  );
}

function overlap(a: Doc, b: Doc) {
  const shared = a.teeth.filter((t) => b.teeth.includes(t)).length;
  return shared * 10 + (a.subtype === b.subtype ? 1 : 0);
}
