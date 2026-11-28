import { useEffect, useRef, useState } from 'react';
import type { MouseEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Crosshair, Palette, Trash2 } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { Patient } from '../../types';
import { DropZone } from '../../ui/DropZone';
import { Empty, Field, PageHead, Spinner, Tabs } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

const VITA = ['A1', 'A2', 'A3', 'A3.5', 'A4', 'B1', 'B2', 'B3', 'B4', 'C1', 'C2', 'C3', 'C4', 'D2', 'D3', 'D4', 'BL1', 'BL2'];

interface Lab {
  L: number;
  a: number;
  b: number;
}
interface Measured {
  lab: Lab;
  quality: { warnings: string[]; glare_fraction: number; gray_unevenness: number; tooth_pixels: number };
  matches?: { shade: string; de00: number; verdict: string }[];
  calibrated?: boolean;
}

type Box = [number, number, number, number];

function Marker({ file, onBoxes }: { file: File; onBoxes: (tooth: Box | null, gray: Box | null) => void }) {
  const [url, setUrl] = useState('');
  const [mode, setMode] = useState<'gray' | 'tooth'>('gray');
  const [gray, setGray] = useState<[number, number] | null>(null);
  const [tooth, setTooth] = useState<[number, number] | null>(null);
  const [size, setSize] = useState(0.05);
  const img = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  const box = (p: [number, number] | null, s: number): Box | null => {
    if (!p || !img.current) return null;
    const aspect = img.current.naturalWidth / img.current.naturalHeight || 1;
    const hx = s / 2;
    const hy = (s * aspect) / 2;
    return [Math.max(0, p[0] - hx), Math.max(0, p[1] - hy), Math.min(1, p[0] + hx), Math.min(1, p[1] + hy)];
  };

  useEffect(() => {
    onBoxes(box(tooth, size * 0.6), box(gray, size));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gray, tooth, size]);

  const click = (e: MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const p: [number, number] = [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
    if (mode === 'gray') {
      setGray(p);
      setMode('tooth');
    } else setTooth(p);
  };
  const style = (p: [number, number] | null, s: number) => {
    const b = box(p, s);
    return b ? { left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` } : undefined;
  };

  return (
    <div className="shade-marker">
      <div className="segmented small">
        <button data-active={mode === 'gray'} onClick={() => setMode('gray')}>
          1 · Tap the gray card
        </button>
        <button data-active={mode === 'tooth'} onClick={() => setMode('tooth')}>
          2 · Tap the middle third of the tooth
        </button>
      </div>
      <div className="shade-photo" onClick={click}>
        {url && <img ref={img} src={url} alt="Shade photo" />}
        {gray && <span className="box box-gray" style={style(gray, size)} />}
        {tooth && <span className="box box-tooth" style={style(tooth, size * 0.6)} />}
      </div>
      <Field label="Sample size">
        <input type="range" min={0.02} max={0.15} step={0.005} value={size} onChange={(e) => setSize(+e.target.value)} />
      </Field>
    </div>
  );
}

export default function Shade() {
  const notify = useToast();
  const { me } = useAuth();
  const [params] = useSearchParams();
  const [tab, setTab] = useState<'measure' | 'calibrate'>('measure');
  const [file, setFile] = useState<File | null>(null);
  const [boxes, setBoxes] = useState<{ tooth: Box | null; gray: Box | null }>({ tooth: null, gray: null });
  const [patient, setPatient] = useState<Patient | null>(null);
  const [tooth, setTooth] = useState('');
  const [shadeName, setShadeName] = useState('A2');
  const [result, setResult] = useState<Measured | null>(null);
  const [busy, setBusy] = useState(false);
  const refs = useApi<{ id: string; shade: string; lab: Lab }[]>('/shade/refs');

  useEffect(() => {
    const pid = params.get('patient');
    if (pid) api.get<Patient>(`/patients/${pid}`).then(setPatient).catch(() => {});
  }, [params]);

  const reset = () => {
    setFile(null);
    setResult(null);
    setBoxes({ tooth: null, gray: null });
  };

  const run = async () => {
    if (!file || !boxes.tooth || !boxes.gray) return;
    setBusy(true);
    try {
      const fields = { file, tooth_box: boxes.tooth.join(','), gray_box: boxes.gray.join(',') };
      if (tab === 'measure') {
        setResult(await api.post<Measured>('/shade/measure', formData({ ...fields, patient_id: patient?.id, tooth: tooth || null })));
      } else {
        await api.post('/shade/refs', formData({ ...fields, shade_name: shadeName }));
        notify(`${shadeName} saved to your shade guide`, 'success');
        refs.reload();
        reset();
        const next = VITA[VITA.indexOf(shadeName) + 1];
        if (next) setShadeName(next);
      }
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  const removeRef = async (id: string) => {
    await api.del(`/shade/refs/${id}`).catch((e) => notify(errorText(e), 'error'));
    refs.reload();
  };

  return (
    <div className="page">
      <PageHead eyebrow="Shade match" title="Pick the crown shade from a photo, not by eye">
        <p className="muted">
          Put an 18% gray card next to the tooth and take a photo with the chair light (no flash glare). We remove the colour cast and brightness
          using the card, measure the tooth in CIELAB, and compare it with <em>your own</em> shade guide photographed the same way.
        </p>
      </PageHead>
      <Tabs
        value={tab}
        onChange={(t) => {
          setTab(t);
          reset();
        }}
        tabs={[
          { id: 'measure', label: 'Measure a tooth' },
          { id: 'calibrate', label: `Your shade guide (${refs.data?.length ?? 0})` },
        ]}
      />
      <div className="grid-2 wide-left">
        <section className="card">
          {file ? (
            <>
              <Marker file={file} onBoxes={(t, g) => setBoxes({ tooth: t, gray: g })} />
              <div className="row-gap">
                <button className="btn btn-primary" disabled={!boxes.tooth || !boxes.gray || busy} onClick={run}>
                  {busy ? <Spinner /> : <Crosshair size={16} />} {tab === 'measure' ? 'Measure shade' : `Save as ${shadeName}`}
                </button>
                <button className="btn btn-ghost" onClick={reset}>
                  New photo
                </button>
              </div>
            </>
          ) : (
            <DropZone onFiles={(f) => setFile(f[0])} accept="image/*" capture icon={<Palette size={22} />} title={tab === 'measure' ? 'Photo of the tooth with a gray card' : `Photo of shade tab ${shadeName} with the gray card`} />
          )}
        </section>
        <section className="card">
          {tab === 'measure' ? (
            <>
              <Field label="Patient (saves the reading to their file)">
                <PatientPicker value={patient} onChange={setPatient} />
              </Field>
              <Field label="Tooth">
                <input className="input" value={tooth} onChange={(e) => setTooth(e.target.value.replace(/\D/g, '').slice(0, 2))} placeholder="11" />
              </Field>
              {result ? (
                <div className="shade-result">
                  <div className="swatch" style={{ background: labToCss(result.lab) }} />
                  <p className="mono">
                    L* {result.lab.L} · a* {result.lab.a} · b* {result.lab.b}
                  </p>
                  {result.quality.warnings.map((w) => (
                    <p key={w} className="form-error">
                      {w}
                    </p>
                  ))}
                  {result.calibrated ? (
                    <div className="stack">
                      {result.matches?.map((m, i) => (
                        <div key={m.shade} className={`match ${i === 0 ? 'best' : ''}`}>
                          <strong>{m.shade}</strong>
                          <span>ΔE00 {m.de00}</span>
                          <span className="muted small">{m.verdict}</span>
                        </div>
                      ))}
                      <p className="muted small">ΔE00 ≤ 0.8 is invisible to most people; ≤ 1.8 is the usual clinical acceptability limit.</p>
                    </div>
                  ) : (
                    <p className="note-box">Photograph your shade tabs once in “Your shade guide” to get matches.</p>
                  )}
                </div>
              ) : (
                <p className="muted">Mark the gray card and the tooth on the photo, then measure.</p>
              )}
            </>
          ) : (
            <>
              <Field label="Shade tab in this photo">
                <select className="input" value={shadeName} onChange={(e) => setShadeName(e.target.value)} disabled={me?.role !== 'doctor'}>
                  {VITA.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </Field>
              {refs.data?.length ? (
                <div className="ref-grid">
                  {refs.data.map((r) => (
                    <div key={r.id} className="ref">
                      <span className="swatch small" style={{ background: labToCss(r.lab) }} />
                      <strong>{r.shade}</strong>
                      <span className="mono muted small">
                        {r.lab.L.toFixed(1)}/{r.lab.a.toFixed(1)}/{r.lab.b.toFixed(1)}
                      </span>
                      {me?.role === 'doctor' && (
                        <button className="icon-btn danger" onClick={() => removeRef(r.id)} aria-label={`Remove ${r.shade}`}>
                          <Trash2 size={13} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <Empty title="No shades yet">Photograph each tab of your VITA guide next to the gray card, same phone, same light.</Empty>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function labToCss({ L, a, b }: Lab) {
  const fy = (L + 16) / 116;
  const fx = fy + a / 500;
  const fz = fy - b / 200;
  const inv = (t: number) => (t > 6 / 29 ? t ** 3 : 3 * (6 / 29) ** 2 * (t - 4 / 29));
  const [X, Y, Z] = [0.95047 * inv(fx), inv(fy), 1.08883 * inv(fz)];
  const lin = [3.2406 * X - 1.5372 * Y - 0.4986 * Z, -0.9689 * X + 1.8758 * Y + 0.0415 * Z, 0.0557 * X - 0.204 * Y + 1.057 * Z];
  const srgb = lin.map((c) => {
    const v = c <= 0.0031308 ? 12.92 * c : 1.055 * Math.max(c, 0) ** (1 / 2.4) - 0.055;
    return Math.round(Math.min(1, Math.max(0, v)) * 255);
  });
  return `rgb(${srgb.join(',')})`;
}
