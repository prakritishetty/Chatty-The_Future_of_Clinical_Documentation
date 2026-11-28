import { Suspense, lazy, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Box, Calculator, Download, FlaskRound, Lightbulb, Play, Video } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useApi, useInterval } from '../../hooks';
import type { Patient, ScanJob } from '../../types';
import { day } from '../../lib/format';
import { DropZone } from '../../ui/DropZone';
import { Empty, Field, PageHead, Spinner, Status } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

const ModelViewer = lazy(() => import('../../ui/ModelViewer'));

const METRIC_LABELS: [string, string, string][] = [
  ['trueness_median_um', 'Typical error (median)', 'µm'],
  ['trueness_p95_um', 'Worst 5% of points', 'µm'],
  ['within_100um_pct', 'Points within 0.1 mm', '%'],
  ['scale_error_pct', 'Size error', '%'],
  ['arch_width_error_um', 'Error across the arch', 'µm'],
  ['completeness_200um_pct', 'Surface captured', '%'],
  ['camera_position_error_median_um', 'Camera tracking error', 'µm'],
];

function Budget() {
  const [f, setF] = useState(1400);
  const [z, setZ] = useState(100);
  const [b, setB] = useState(15);
  const [n, setN] = useState(4);
  const [data, setData] = useState<{ table: [string, number][]; f_px_for_target: number } | null>(null);
  useEffect(() => {
    const t = window.setTimeout(() => {
      api.get<{ table: [string, number][]; f_px_for_target: number }>(`/scans/budget?f_px=${f}&distance_mm=${z}&baseline_mm=${b}&views=${n}&target_um=50`).then(setData).catch(() => {});
    }, 250);
    return () => window.clearTimeout(t);
  }, [f, z, b, n]);
  return (
    <section className="card">
      <div className="card-head">
        <h3>
          <Calculator size={16} /> Accuracy maths
        </h3>
      </div>
      <p className="muted small">
        Depth error from two views is Z²·σ/(f·B): it grows with distance squared and shrinks with resolution and camera travel. Play with it.
      </p>
      <div className="form-grid tight">
        <Field label={`Focal length ${f} px`} hint="≈0.75 × image width">
          <input type="range" min={400} max={3200} step={50} value={f} onChange={(e) => setF(+e.target.value)} />
        </Field>
        <Field label={`Distance ${z} mm`}>
          <input type="range" min={40} max={200} step={5} value={z} onChange={(e) => setZ(+e.target.value)} />
        </Field>
        <Field label={`Camera travel between views ${b} mm`}>
          <input type="range" min={3} max={60} step={1} value={b} onChange={(e) => setB(+e.target.value)} />
        </Field>
        <Field label={`Views per point ${n}`}>
          <input type="range" min={2} max={12} step={1} value={n} onChange={(e) => setN(+e.target.value)} />
        </Field>
      </div>
      {data && (
        <table className="table">
          <tbody>
            {data.table.map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="num">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && <p className="muted small">For 50 µm of depth noise at this distance you need about {data.f_px_for_target} px of focal length.</p>}
    </section>
  );
}

export default function Scan3D() {
  const notify = useToast();
  const [params] = useSearchParams();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [arch, setArch] = useState('model');
  const [square, setSquare] = useState('7');
  const [video, setVideo] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const { data, reload } = useApi<ScanJob[]>('/scans');
  const running = (data ?? []).some((j) => j.status === 'queued' || j.status === 'processing');
  useInterval(reload, running ? 2500 : null);

  useEffect(() => {
    const pid = params.get('patient');
    if (pid) api.get<Patient>(`/patients/${pid}`).then(setPatient).catch(() => {});
  }, [params]);

  const shown = (data ?? []).find((j) => j.id === selected) ?? (data ?? []).find((j) => j.model_url) ?? null;

  const upload = async () => {
    if (!video) return;
    setBusy(true);
    try {
      const job = await api.post<ScanJob>('/scans', formData({ video, patient_id: patient?.id, arch, square_mm: square }));
      setSelected(job.id);
      setVideo(null);
      notify('Video received. Building the 3D model…', 'success');
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  const benchmark = async (preset: string) => {
    try {
      const job = await api.post<ScanJob>('/scans/benchmark', { preset });
      setSelected(job.id);
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  return (
    <div className="page wide">
      <PageHead eyebrow="3D scan · research preview" title="A dental 3D scan from a phone video">
        <p className="muted">
          A printed marker gives every video frame its exact position, so the model has true millimetre scale and does not drift. Start with a
          dental model (typodont) on the marker; measure, then move to patients.
        </p>
      </PageHead>

      <div className="grid-2">
        <section className="card">
          <div className="card-head">
            <h3>
              <Lightbulb size={16} /> How to capture
            </h3>
          </div>
          <ol className="steps">
            <li>
              Print the marker at 100% and check the black bar is exactly 20 mm.{' '}
              <a className="btn btn-ghost btn-sm" href={`/api/scans/marker.png?square_mm=${square || 7}`} target="_blank" rel="noreferrer">
                <Download size={14} /> Marker
              </a>
            </li>
            <li>Place the model (or bite tray) on the marker. The marker must not move relative to the teeth.</li>
            <li>
              <strong>Flash off, chair light on.</strong> A light that moves with the phone fools the depth matching (we measured it).
            </li>
            <li>Lock focus, hold 10 cm away, and circle slowly for 20–30 s, keeping the whole marker in view.</li>
            <li>Upload the video below. A cross-polarising filter or a light dusting of scan spray helps on shiny enamel.</li>
          </ol>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>
              <Video size={16} /> New scan
            </h3>
          </div>
          <Field label="Patient (optional)">
            <PatientPicker value={patient} onChange={setPatient} />
          </Field>
          <div className="form-grid tight">
            <Field label="What">
              <select className="input" value={arch} onChange={(e) => setArch(e.target.value)}>
                <option value="model">Dental model</option>
                <option value="upper">Upper arch</option>
                <option value="lower">Lower arch</option>
              </select>
            </Field>
            <Field label="Marker square (mm)" hint="Measure the printed square">
              <input className="input" value={square} onChange={(e) => setSquare(e.target.value)} inputMode="decimal" />
            </Field>
          </div>
          {video ? (
            <div className="picked">
              <Video size={16} /> {video.name}
              <button className="btn btn-ghost btn-sm" onClick={() => setVideo(null)}>
                Change
              </button>
            </div>
          ) : (
            <DropZone onFiles={(f) => setVideo(f[0])} accept="video/*" title="Drop the scan video" hint="MP4 or MOV, up to 400 MB" />
          )}
          <div className="row-gap">
            <button className="btn btn-primary" disabled={!video || busy} onClick={upload}>
              {busy ? <Spinner /> : <Box size={16} />} Build 3D model
            </button>
            <button className="btn btn-ghost" onClick={() => benchmark('quick')}>
              <FlaskRound size={16} /> Run accuracy test
            </button>
          </div>
          <p className="muted small">
            The accuracy test renders a known synthetic arch, reconstructs it blind and scores it against the truth (about a minute).
          </p>
        </section>
      </div>

      <div className="grid-2 wide-left">
        <section className="card">
          {shown?.model_url ? (
            <Suspense fallback={<Spinner label="Loading viewer…" />}>
              <ModelViewer key={shown.model_url} url={shown.model_url} />
            </Suspense>
          ) : (
            <Empty icon={<Box size={22} />} title="No model yet">
              Run the accuracy test to see the pipeline end to end.
            </Empty>
          )}
          {shown?.metrics?.metrics && (
            <div className="metric-grid">
              {METRIC_LABELS.filter(([k]) => shown.metrics.metrics?.[k] !== undefined && shown.metrics.metrics?.[k] !== null).map(([k, label, unit]) => (
                <div key={k} className="metric">
                  <span className="muted small">{label}</span>
                  <strong>
                    {shown.metrics.metrics?.[k]} {unit}
                  </strong>
                </div>
              ))}
            </div>
          )}
          {shown?.metrics?.stats && (
            <p className="muted small">
              {String(shown.metrics.stats.frames_posed)} of {String(shown.metrics.stats.frames_total)} frames tracked · marker fit{' '}
              {String(shown.metrics.stats.marker_rms_px)} px · predicted error{' '}
              {String((shown.metrics.stats.predicted as Record<string, unknown> | undefined)?.total_um ?? '–')} µm
              {shown.metrics.seconds ? ` · ${shown.metrics.seconds}s` : ''}
            </p>
          )}
        </section>
        <section className="card">
          <div className="card-head">
            <h3>Scans</h3>
          </div>
          {data?.length ? (
            <div className="stack">
              {data.map((j) => (
                <button key={j.id} className="queue-row" data-active={shown?.id === j.id} onClick={() => setSelected(j.id)}>
                  {j.kind === 'benchmark' ? <FlaskRound size={16} /> : <Video size={16} />}
                  <span className="grow">
                    <strong>{j.kind === 'benchmark' ? 'Accuracy test' : `${j.arch} scan`}</strong>
                    <span className="muted small">{day(j.created_at, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}</span>
                    {j.status === 'processing' && (
                      <span className="progress">
                        <span style={{ width: `${Math.round(j.progress * 100)}%` }} />
                      </span>
                    )}
                    {j.error && <span className="danger-text small">{j.error}</span>}
                  </span>
                  <Status value={j.status} />
                  {j.status === 'done' && <Play size={14} />}
                </button>
              ))}
            </div>
          ) : (
            <p className="muted">No scans yet.</p>
          )}
        </section>
      </div>
      <Budget />
    </div>
  );
}
