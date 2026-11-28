import { useState } from 'react';
import { FileText } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useApi } from '../../hooks';
import type { Doc } from '../../types';
import { day } from '../../lib/format';
import { DropZone } from '../../ui/DropZone';
import { ImageViewer } from '../../ui/ImageViewer';
import { Empty, Field, Skeleton, Spinner } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

export default function PatientFiles() {
  const notify = useToast();
  const { data, reload } = useApi<Doc[]>('/portal/documents');
  const [kind, setKind] = useState('report');
  const [busy, setBusy] = useState(false);
  const [viewer, setViewer] = useState<Doc | null>(null);

  const upload = async (files: File[]) => {
    setBusy(true);
    try {
      for (const file of files) await api.post('/portal/documents', formData({ file, kind, title: file.name }));
      notify('Sent to your clinic', 'success');
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="pstack">
      <h1>Reports & X-rays</h1>
      <section className="pcard">
        <Field label="What are you sending?">
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="report">A test report</option>
            <option value="radiograph">An X-ray / OPG</option>
            <option value="photo">A photo of my teeth</option>
            <option value="prescription">A prescription from another doctor</option>
            <option value="other">Something else</option>
          </select>
        </Field>
        {busy ? <Spinner label="Sending…" /> : <DropZone onFiles={upload} multiple capture title="Send to the clinic" hint="Photos or PDFs" />}
      </section>
      {!data ? (
        <Skeleton lines={4} />
      ) : data.length ? (
        <div className="thumb-grid">
          {data.map((d) => (
            <button key={d.id} className="doc-card plain" onClick={() => (d.mime.startsWith('image/') ? setViewer(d) : window.open(d.url, '_blank'))}>
              <span className="doc-thumb">{d.thumb_url ? <img src={d.thumb_url} alt="" loading="lazy" /> : <FileText size={26} />}</span>
              <span className="doc-meta">
                <strong>{d.subtype || d.title}</strong>
                <span className="muted small">
                  {d.uploaded_via === 'patient' ? 'You sent' : 'From the clinic'} · {day(d.taken_on || d.created_at, { day: 'numeric', month: 'short', year: 'numeric' })}
                </span>
              </span>
            </button>
          ))}
        </div>
      ) : (
        <Empty title="Nothing here yet">X-rays the clinic shares with you and reports you send appear here.</Empty>
      )}
      {viewer && <ImageViewer doc={viewer} others={data?.filter((d) => d.kind === 'radiograph') ?? []} onClose={() => setViewer(null)} />}
    </div>
  );
}
