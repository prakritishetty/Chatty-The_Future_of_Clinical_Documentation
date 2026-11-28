import { useState } from 'react';
import { Pill, Volume2 } from 'lucide-react';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { Visit } from '../../types';
import { LANGUAGES, day, procedureLabel, speak } from '../../lib/format';
import { Empty, Skeleton } from '../../ui/kit';
import { printPrescription } from '../../lib/print';

export default function PatientVisits() {
  const { settings, me } = useAuth();
  const { data } = useApi<Visit[]>('/portal/visits');
  const [lang, setLang] = useState<string | null>(null);
  if (!data) return <Skeleton lines={6} />;
  return (
    <div className="pstack">
      <h1>My visits</h1>
      {data.length ? (
        data.map((v) => {
          const langs = Object.keys(v.summary);
          const l = lang && v.summary[lang] ? lang : langs.find((k) => k !== 'en') ?? 'en';
          const text = v.summary[l] ?? '';
          return (
            <article key={v.id} className="pcard">
              <p className="eyebrow">{day(v.visit_date, { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' })}</p>
              {!!v.procedures.length && (
                <div className="chips wrap">
                  {v.procedures.map((p) => (
                    <span key={p} className="chip chip-proc">
                      {procedureLabel(p)}
                    </span>
                  ))}
                  {v.teeth.map((t) => (
                    <span key={t} className="chip chip-tooth">
                      tooth {t}
                    </span>
                  ))}
                </div>
              )}
              {langs.length > 1 && (
                <div className="segmented small">
                  {langs.map((k) => (
                    <button key={k} data-active={k === l} onClick={() => setLang(k)}>
                      {LANGUAGES[k]?.label.split(' ')[0] ?? k}
                    </button>
                  ))}
                </div>
              )}
              <p className="psummary">{text}</p>
              <div className="row-gap">
                <button className="btn btn-ghost btn-sm" onClick={() => speak(text, LANGUAGES[l]?.speech)}>
                  <Volume2 size={14} /> Listen
                </button>
                {v.prescription?.items.length ? (
                  <button
                    className="btn btn-ghost btn-sm"
                    onClick={() => printPrescription(settings, { name: me?.name ?? '', age: null, sex: null }, v.visit_date, v.prescription!.items, v.prescription!.advice)}
                  >
                    <Pill size={14} /> Prescription
                  </button>
                ) : null}
              </div>
            </article>
          );
        })
      ) : (
        <Empty title="No visits yet">After your visit, a simple summary appears here in your language.</Empty>
      )}
    </div>
  );
}
