import { useMemo, useState } from 'react';
import { BookOpen, CheckCircle2, ChevronRight, Plus, RotateCw, SkipForward, Trash2, UserPlus, X } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useApi, useInterval } from '../../hooks';
import type { Candidate, DiaryEntry, DiaryPage, DiaryPageDetail, Patient } from '../../types';
import { day, procedureLabel } from '../../lib/format';
import { DropZone } from '../../ui/DropZone';
import { Empty, PageHead, Spinner, Stat, Status } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

interface Row {
  key: string;
  date: string;
  dateSource: string;
  dateWritten: string;
  name: string;
  phone: string;
  text: string;
  teeth: number[];
  procedures: string[];
  charged: number | null;
  paid: number | null;
  candidates: Candidate[];
  patient: { id: string; name: string } | null;
  asNew: boolean;
  skip: boolean;
}

const SOURCE_HINT: Record<string, string> = {
  page: 'from the date at the top of the page',
  'entry above': 'same day as the entry above',
  'previous page': 'carried over from the previous page',
  missing: 'no date found: please fill it in',
};

let counter = 0;
const nextKey = () => `row-${++counter}`;

function toRow(e: DiaryEntry): Row {
  const candidates = e.candidates ?? [];
  const match = candidates.find((c) => c.id === e.patient_id);
  return {
    key: nextKey(),
    date: e.date ?? '',
    dateSource: e.date_source ?? 'missing',
    dateWritten: e.date_written ?? '',
    name: e.name ?? '',
    phone: e.phone ?? '',
    text: e.text ?? '',
    teeth: e.teeth ?? [],
    procedures: e.procedures ?? [],
    charged: e.charged ?? null,
    paid: e.paid ?? null,
    candidates,
    patient: match ? { id: match.id, name: match.name } : null,
    asNew: !match && !candidates.length && !!e.name,
    skip: false,
  };
}

function blankRow(date: string): Row {
  return {
    key: nextKey(), date, dateSource: date ? 'entry above' : 'missing', dateWritten: '', name: '', phone: '', text: '',
    teeth: [], procedures: [], charged: null, paid: null, candidates: [], patient: null, asNew: false, skip: false,
  };
}

const money = (v: string) => (v.replace(/\D/g, '') ? Number(v.replace(/\D/g, '')) : null);

function EntryRow({ row, index, onChange, onRemove }: { row: Row; index: number; onChange: (p: Partial<Row>) => void; onRemove: () => void }) {
  const choose = (p: { id: string; name: string } | Patient | null) => onChange({ patient: p ? { id: p.id, name: p.name } : null, asNew: false });
  return (
    <div className="diary-row" data-skip={row.skip}>
      <div className="diary-row-top">
        <span className="diary-no">{index + 1}</span>
        <input className="input" type="date" value={row.date} onChange={(e) => onChange({ date: e.target.value, dateSource: 'written' })} />
        <span className="muted small grow">
          {row.dateWritten ? `written “${row.dateWritten}”` : SOURCE_HINT[row.dateSource] ?? ''}
        </span>
        <label className="check small">
          <input type="checkbox" checked={row.skip} onChange={(e) => onChange({ skip: e.target.checked })} /> Not a patient
        </label>
        <button className="icon-btn danger" onClick={onRemove} aria-label="Remove entry">
          <Trash2 size={14} />
        </button>
      </div>
      {!row.skip && (
        <>
          <div className="diary-who">
            {row.patient ? (
              <span className="chip chip-ok">
                <CheckCircle2 size={13} /> {row.patient.name}
                <button className="chip-x" onClick={() => choose(null)} aria-label="Change patient">
                  <X size={12} />
                </button>
              </span>
            ) : row.asNew ? (
              <span className="diary-new">
                <UserPlus size={14} />
                <input className="input" value={row.name} placeholder="Name" onChange={(e) => onChange({ name: e.target.value })} />
                <input className="input phone" value={row.phone} placeholder="Phone (optional)" onChange={(e) => onChange({ phone: e.target.value })} />
                <button className="btn btn-ghost btn-sm" onClick={() => onChange({ asNew: false })}>
                  Existing patient
                </button>
              </span>
            ) : (
              <div className="stack tight">
                {!!row.name && <span className="muted small">Written: “{row.name}”{row.phone ? ` · ${row.phone}` : ''}</span>}
                {!!row.candidates.length && (
                  <div className="chips wrap">
                    {row.candidates.map((c) => (
                      <button key={c.id} className="chip chip-btn" onClick={() => choose(c)}>
                        {c.name} <span className="score">{Math.round(c.score * 100)}%</span>
                      </button>
                    ))}
                  </div>
                )}
                <PatientPicker value={null} onChange={choose} allowNew onNew={(name) => onChange({ asNew: true, name })} />
                <button className="btn btn-ghost btn-sm" onClick={() => onChange({ asNew: true })}>
                  <UserPlus size={14} /> New patient{row.name ? `: ${row.name}` : ''}
                </button>
              </div>
            )}
          </div>
          <textarea
            className="textarea small"
            value={row.text}
            onChange={(e) => onChange({ text: e.target.value })}
            placeholder="What the diary says: RCT 36 1st sitting, pd 1500…"
          />
          <div className="diary-row-foot">
            <span className="chips">
              {row.procedures.map((p) => (
                <span key={p} className="chip chip-proc">
                  {procedureLabel(p)}
                </span>
              ))}
              {row.teeth.map((t) => (
                <span key={t} className="chip chip-tooth">
                  {t}
                </span>
              ))}
            </span>
            <label className="money">
              Charged ₹
              <input className="input amount" inputMode="numeric" value={row.charged ?? ''} onChange={(e) => onChange({ charged: money(e.target.value) })} />
            </label>
            <label className="money">
              Paid ₹
              <input className="input amount" inputMode="numeric" value={row.paid ?? ''} onChange={(e) => onChange({ paid: money(e.target.value) })} />
            </label>
          </div>
        </>
      )}
    </div>
  );
}

function Review({ page, onDone }: { page: DiaryPageDetail; onDone: () => void }) {
  const notify = useToast();
  const entries = page.result.entries ?? [];
  const [rows, setRows] = useState<Row[]>(entries.length ? entries.map(toRow) : [blankRow(page.result.page_date ?? '')]);
  const [zoom, setZoom] = useState(1);
  const [busy, setBusy] = useState(false);

  const update = (key: string, patch: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const active = rows.filter((r) => !r.skip);
  const problems = active.filter((r) => !r.date || !r.text.trim() || !(r.patient || (r.asNew && r.name.trim())));

  const file = async () => {
    setBusy(true);
    try {
      const res = await api.post<{ filed: number; new_patients: number }>(`/imports/${page.id}/file`, {
        entries: active.map((r) => ({
          date: r.date,
          text: r.text.trim(),
          patient_id: r.patient?.id ?? null,
          new_patient_name: r.patient ? null : r.name.trim(),
          new_patient_phone: r.patient ? null : r.phone.trim() || null,
          teeth: r.teeth,
          charged: r.charged,
          paid: r.paid,
        })),
      });
      notify(`Filed ${res.filed} entr${res.filed === 1 ? 'y' : 'ies'}${res.new_patients ? ` · ${res.new_patients} new patient${res.new_patients > 1 ? 's' : ''}` : ''}`, 'success');
      onDone();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  const skip = async () => {
    await api.post(`/imports/${page.id}/skip`).catch((e) => notify(errorText(e), 'error'));
    onDone();
  };
  const readAgain = async () => {
    await api.post(`/imports/${page.id}/retry`).catch((e) => notify(errorText(e), 'error'));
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
          {page.document && <img src={page.document.url} alt={`Diary page ${page.page_no + 1}`} style={{ width: `${zoom * 100}%` }} />}
        </div>
      </div>
      <div className="review-form">
        <div className="row-between">
          <h4>
            Page {page.page_no + 1}
            {page.result.page_date ? ` · ${day(page.result.page_date, { day: 'numeric', month: 'short', year: 'numeric' })}` : ''}
          </h4>
          {page.manual && (
            <button className="btn btn-ghost btn-sm" onClick={readAgain}>
              <RotateCw size={13} /> Read again
            </button>
          )}
        </div>
        {page.result.demo && (
          <p className="note-box">
            Demo page: the demo script typed in these entries to show what automatic reading returns. With an NVIDIA key, your own pages are read
            the same way.
          </p>
        )}
        {page.manual ? (
          <p className="note-box">
            {page.error ?? 'This page was not read automatically.'} Type one entry per patient while looking at the page — the date carries
            down from the entry above.
          </p>
        ) : (
          <p className="muted small">
            {page.result.demo ? 'Demo entries' : `Read automatically · legibility ${page.result.legibility ?? 'fair'}`}. Check each name, date and
            amount against the page; anything that
            is not about a patient can be ticked “Not a patient”.
          </p>
        )}
        {!!page.result.other_notes?.length && (
          <p className="muted small">Also on this page (kept with the photo): {page.result.other_notes.join(' · ')}</p>
        )}
        <div className="stack">
          {rows.map((r, i) => (
            <EntryRow
              key={r.key}
              row={r}
              index={i}
              onChange={(p) => update(r.key, p)}
              onRemove={() => setRows((all) => all.filter((x) => x.key !== r.key))}
            />
          ))}
        </div>
        <button className="btn btn-ghost btn-sm" onClick={() => setRows((all) => [...all, blankRow(all.at(-1)?.date ?? page.result.page_date ?? '')])}>
          <Plus size={13} /> Add an entry
        </button>
        <div className="draft-actions">
          <button className="btn btn-ghost" onClick={skip}>
            <SkipForward size={15} /> Skip page
          </button>
          <button className="btn btn-primary btn-lg" disabled={busy || !active.length || problems.length > 0} onClick={file} title={problems.length ? 'Every entry needs a date, a patient and some text' : undefined}>
            <CheckCircle2 size={17} /> File {active.length} entr{active.length === 1 ? 'y' : 'ies'} &amp; next
          </button>
        </div>
        {problems.length > 0 && (
          <p className="muted small">
            {problems.length === 1 ? 'Entry' : 'Entries'} {problems.map((r) => rows.indexOf(r) + 1).join(', ')} still need
            {problems.length === 1 ? 's' : ''} a date, a patient and some text.
          </p>
        )}
      </div>
    </div>
  );
}

function randomId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
}

export default function ImportNotes() {
  const notify = useToast();
  const [uploading, setUploading] = useState(0);
  const [activeId, setActiveId] = useState<string | null>(null);
  const { data, reload } = useApi<{ items: DiaryPage[]; counts: Record<string, number> }>('/imports?status=queued,processing,review,failed');
  const counts = data?.counts ?? {};
  const pending = (counts.queued ?? 0) + (counts.processing ?? 0);
  useInterval(reload, pending ? 4000 : null);

  const reviewable = useMemo(() => (data?.items ?? []).filter((p) => p.status === 'review'), [data]);
  const active = reviewable.find((p) => p.id === activeId) ?? reviewable[0] ?? null;
  const detail = useApi<DiaryPageDetail>(active ? `/imports/${active.id}` : null);

  const upload = async (files: File[]) => {
    setUploading(files.length);
    const batch = randomId();
    try {
      for (let i = 0; i < files.length; i += 10) {
        const fd = formData({ batch, offset: i });
        files.slice(i, i + 10).forEach((f) => fd.append('files', f, f.name));
        await api.post('/imports', fd);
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
      <PageHead eyebrow="Digitise old diaries" title="Turn the old diaries into patient histories">
        <p className="muted">
          Photograph the diary pages in order. Every patient written on a page becomes their own entry, dated from the page, matched to the
          right patient (or a new one) — you just check and file.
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
          {uploading ? (
            <Spinner label={`Uploading ${uploading} page${uploading > 1 ? 's' : ''}…`} />
          ) : (
            <DropZone
              onFiles={upload}
              multiple
              capture
              accept="image/jpeg,image/png,image/webp"
              icon={<BookOpen size={22} />}
              title="Drop photos of diary pages"
              hint="Add them in diary order (up to 60 at a time): a date at the top of one page carries onto the next. Flat page, good light."
            />
          )}
          <h4>Pages</h4>
          <div className="stack">
            {(data?.items ?? []).map((p) => (
              <button key={p.id} className="queue-row" data-active={active?.id === p.id} onClick={() => p.status === 'review' && setActiveId(p.id)}>
                {p.document?.thumb_url && <img src={p.document.thumb_url} alt="" />}
                <span className="grow">
                  <strong>Page {p.page_no + 1}</strong>
                  <span className="muted small">
                    {p.page_date || p.first_date
                      ? day(p.page_date || p.first_date, { day: 'numeric', month: 'short', year: 'numeric' }) + (p.page_date ? '' : ' (carried over)')
                      : 'no date yet'}
                    {p.entries_count ? ` · ${p.entries_count} entries` : ''}
                  </span>
                </span>
                <Status value={p.status} />
                {p.status === 'failed' && (
                  <span
                    className="icon-btn"
                    role="button"
                    title={p.error ?? 'Retry'}
                    onClick={(e) => {
                      e.stopPropagation();
                      api.post(`/imports/${p.id}/retry`).then(reload);
                    }}
                  >
                    <RotateCw size={14} />
                  </span>
                )}
                {p.status === 'review' && <ChevronRight size={16} />}
              </button>
            ))}
            {!data?.items.length && <p className="muted">No pages waiting.</p>}
          </div>
        </section>
        <section className="card">
          {active && detail.data?.id === active.id ? (
            <Review key={active.id} page={detail.data} onDone={() => { setActiveId(null); reload(); }} />
          ) : active ? (
            <Spinner label="Opening the page…" />
          ) : (
            <Empty icon={<BookOpen size={22} />} title="Nothing to check right now">
              Add diary pages on the left. Each one opens here with its entries laid out next to the photo.
            </Empty>
          )}
        </section>
      </div>
    </div>
  );
}
