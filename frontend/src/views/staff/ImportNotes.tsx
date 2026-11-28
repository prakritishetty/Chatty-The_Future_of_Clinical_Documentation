import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, ChevronRight, Plus, RotateCw, ScanText, SkipForward, Trash2, UserPlus } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useApi, useInterval } from '../../hooks';
import type { ImportEntry, ImportJob, Patient } from '../../types';
import { day } from '../../lib/format';
import { DropZone } from '../../ui/DropZone';
import { Empty, Field, PageHead, Spinner, Stat, Status } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

function Review({ job, onDone }: { job: ImportJob; onDone: () => void }) {
  const notify = useToast();
  const extracted = job.result.patient ?? {};
  const [patient, setPatient] = useState<Patient | null>(null);
  const [isNew, setIsNew] = useState(false);
  const [newP, setNewP] = useState({ name: extracted.name ?? '', phone: extracted.phone ?? '', age: extracted.age ? String(extracted.age) : '', file_no: extracted.file_no ?? '' });
  const [entries, setEntries] = useState<ImportEntry[]>(
    job.result.entries?.length ? job.result.entries : [{ date: '', text: '', teeth: [], amount: null }],
  );
  const [zoom, setZoom] = useState(1);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (job.patient_id) api.get<Patient>(`/patients/${job.patient_id}`).then(setPatient).catch(() => {});
  }, [job.patient_id]);

  const update = (i: number, patch: Partial<ImportEntry>) => setEntries(entries.map((e, j) => (j === i ? { ...e, ...patch } : e)));

  const approve = async () => {
    setBusy(true);
    try {
      await api.post(`/imports/${job.id}/approve`, {
        patient_id: isNew ? null : patient?.id,
        new_patient: isNew ? { name: newP.name, phone: newP.phone || null, age: newP.age ? Number(newP.age) : null, file_no: newP.file_no || null } : null,
        entries: entries
          .filter((e) => e.text.trim())
          .map((e) => ({ date: e.date || null, text: e.text, teeth: e.teeth, amount: e.amount || null })),
      });
      notify('Page filed', 'success');
      onDone();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  const skip = async () => {
    await api.post(`/imports/${job.id}/skip`).catch(() => {});
    onDone();
  };

  return (
    <div className="review">
      <div className="review-page">
        <div className="review-zoom">
          <button className="btn btn-ghost btn-sm" onClick={() => setZoom((z) => Math.max(1, z - 0.5))}>−</button>
          <span>{Math.round(zoom * 100)}%</span>
          <button className="btn btn-ghost btn-sm" onClick={() => setZoom((z) => Math.min(4, z + 0.5))}>+</button>
        </div>
        <div className="review-scroll">
          {job.document && <img src={job.document.url} alt="Handwritten page" style={{ width: `${zoom * 100}%` }} />}
        </div>
      </div>
      <div className="review-form">
        {job.result.manual ? (
          <p className="note-box">
            Automatic reading is off (no AI key), so type the entries while looking at the page. Everything else — filing, tooth chart, search,
            bills — still works.
          </p>
        ) : (
          <p className="muted small">
            Read automatically · legibility {job.result.legibility ?? 'fair'}. Check names, dates and amounts against the page.
          </p>
        )}
        <h4>Whose page is this?</h4>
        {isNew ? (
          <div className="form-grid tight">
            <input className="input" value={newP.name} onChange={(e) => setNewP({ ...newP, name: e.target.value })} placeholder="Name" />
            <input className="input" value={newP.phone} onChange={(e) => setNewP({ ...newP, phone: e.target.value })} placeholder="Phone" />
            <input className="input" value={newP.age} onChange={(e) => setNewP({ ...newP, age: e.target.value })} placeholder="Age" />
            <input className="input" value={newP.file_no} onChange={(e) => setNewP({ ...newP, file_no: e.target.value })} placeholder="File no." />
            <button className="btn btn-ghost btn-sm" onClick={() => setIsNew(false)}>
              Pick existing instead
            </button>
          </div>
        ) : (
          <>
            {!!job.candidates.length && !patient && (
              <div className="chips wrap">
                {job.candidates.map((c) => (
                  <button key={c.id} className="chip chip-btn" onClick={() => api.get<Patient>(`/patients/${c.id}`).then(setPatient)}>
                    {c.name} <span className="score">{Math.round(c.score * 100)}%</span>
                  </button>
                ))}
              </div>
            )}
            <PatientPicker value={patient} onChange={setPatient} allowNew onNew={(name) => { setNewP({ ...newP, name }); setIsNew(true); }} />
            {!patient && (
              <button className="btn btn-ghost btn-sm" onClick={() => setIsNew(true)}>
                <UserPlus size={14} /> New patient{extracted.name ? `: ${extracted.name}` : ''}
              </button>
            )}
          </>
        )}

        <div className="row-between">
          <h4>Entries on this page</h4>
          <button className="btn btn-ghost btn-sm" onClick={() => setEntries([...entries, { date: '', text: '', teeth: [], amount: null }])}>
            <Plus size={13} /> Entry
          </button>
        </div>
        {entries.map((e, i) => (
          <div key={i} className="entry">
            <div className="entry-top">
              <input className="input" type="date" value={e.date} onChange={(ev) => update(i, { date: ev.target.value })} />
              {e.date_written && <span className="muted small">written “{e.date_written}”</span>}
              <input
                className="input amount"
                inputMode="numeric"
                placeholder="₹ paid"
                value={e.amount ?? ''}
                onChange={(ev) => update(i, { amount: ev.target.value ? Number(ev.target.value.replace(/\D/g, '')) : null })}
              />
              <button className="icon-btn danger" onClick={() => setEntries(entries.filter((_, j) => j !== i))} aria-label="Remove entry">
                <Trash2 size={14} />
              </button>
            </div>
            <textarea className="textarea small" value={e.text} onChange={(ev) => update(i, { text: ev.target.value })} placeholder="c/o pain 46, RCT started…" />
            {!!e.teeth.length && <p className="muted small">Teeth: {e.teeth.join(', ')}</p>}
          </div>
        ))}
        <div className="draft-actions">
          <button className="btn btn-ghost" onClick={skip}>
            <SkipForward size={15} /> Skip page
          </button>
          <button
            className="btn btn-primary btn-lg"
            disabled={busy || (!patient && !(isNew && newP.name.trim())) || !entries.some((e) => e.text.trim())}
            onClick={approve}
          >
            <CheckCircle2 size={17} /> File it &amp; next
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ImportNotes() {
  const notify = useToast();
  const [forPatient, setForPatient] = useState<Patient | null>(null);
  const [uploading, setUploading] = useState<number>(0);
  const [activeId, setActiveId] = useState<string | null>(null);
  const { data, reload } = useApi<{ items: ImportJob[]; counts: Record<string, number> }>('/imports?status=queued,processing,review,failed');
  const counts = data?.counts ?? {};
  const pending = (counts.queued ?? 0) + (counts.processing ?? 0);
  useInterval(reload, pending ? 4000 : null);

  const reviewable = useMemo(() => (data?.items ?? []).filter((j) => j.status === 'review'), [data]);
  const active = reviewable.find((j) => j.id === activeId) ?? reviewable[0] ?? null;

  const upload = async (files: File[]) => {
    setUploading(files.length);
    try {
      for (let i = 0; i < files.length; i += 10) {
        await api.post('/imports', (() => {
          const fd = formData({ patient_id: forPatient?.id });
          files.slice(i, i + 10).forEach((f) => fd.append('files', f, f.name));
          return fd;
        })());
      }
      notify(`${files.length} page${files.length > 1 ? 's' : ''} added. Reading them now…`, 'success');
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setUploading(0);
    }
  };

  return (
    <div className="page wide">
      <PageHead eyebrow="Digitise old notes" title="Turn the paper files into searchable records">
        <p className="muted">
          Photograph each case sheet (a phone is fine). Every page is read, matched to the patient, and filed with dates, teeth and amounts —
          you just check it.
        </p>
      </PageHead>
      <div className="stat-row">
        <Stat label="Filed" value={counts.done ?? 0} note="pages so far" tone="gold" />
        <Stat label="To check" value={counts.review ?? 0} />
        <Stat label="Reading" value={pending} note={pending ? <Spinner /> : 'idle'} />
        <Stat label="Skipped" value={counts.skipped ?? 0} />
      </div>

      <div className="grid-2 wide-right">
        <section className="card">
          <Field label="All these pages belong to (optional)">
            <PatientPicker value={forPatient} onChange={setForPatient} />
          </Field>
          {uploading ? (
            <Spinner label={`Uploading ${uploading} page${uploading > 1 ? 's' : ''}…`} />
          ) : (
            <DropZone
              onFiles={upload}
              multiple
              capture
              accept="image/jpeg,image/png,image/webp"
              icon={<ScanText size={22} />}
              title="Drop photos of case sheets"
              hint="Batch up to 60 at a time. Flat page, good light, whole page in frame."
            />
          )}
          <h4>Queue</h4>
          <div className="stack">
            {(data?.items ?? []).map((j) => (
              <button key={j.id} className="queue-row" data-active={active?.id === j.id} onClick={() => j.status === 'review' && setActiveId(j.id)}>
                {j.document?.thumb_url && <img src={j.document.thumb_url} alt="" />}
                <span className="grow">
                  <strong>{j.result.patient?.name || j.document?.title || 'Page'}</strong>
                  <span className="muted small">{day(j.created_at, { day: 'numeric', month: 'short' })}</span>
                </span>
                <Status value={j.status} />
                {j.status === 'failed' && (
                  <span
                    className="icon-btn"
                    role="button"
                    title={j.error ?? 'Retry'}
                    onClick={(e) => {
                      e.stopPropagation();
                      api.post(`/imports/${j.id}/retry`).then(reload);
                    }}
                  >
                    <RotateCw size={14} />
                  </span>
                )}
                {j.status === 'review' && <ChevronRight size={16} />}
              </button>
            ))}
            {!data?.items.length && <p className="muted">No pages waiting.</p>}
          </div>
        </section>
        <section className="card">
          {active ? (
            <Review key={active.id} job={active} onDone={() => { setActiveId(null); reload(); }} />
          ) : (
            <Empty icon={<ScanText size={22} />} title="Nothing to check right now">
              Add pages on the left. Tip: do one patient's file at a time and pick them above — matching is then instant.
            </Empty>
          )}
        </section>
      </div>
    </div>
  );
}
