import { useState, useEffect } from 'react';
import type { ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { User, Phone, Mail, Clock, AlertTriangle, Edit2, Save, X } from 'lucide-react';
import { clinic, specialty } from '../config/specialty';

export default function PatientDetailView() {
  const { id } = useParams<{ id: string }>();

  const patient = useLiveQuery(() => db.patients.get(id || ''), [id]);
  const visits = useLiveQuery(
    () => db.visits.where('patientId').equals(id || '').reverse().sortBy('date'),
    [id]
  ) || [];

  const [isEditing, setIsEditing] = useState(false);
  const [formData, setFormData] = useState({ email: '', phone: '', preferredHours: '', age: '' });

  useEffect(() => {
    if (patient && !isEditing) {
      setFormData({
        email: patient.email || '',
        phone: patient.phone || '',
        preferredHours: patient.preferredHours || '',
        age: patient.dob && patient.dob !== 'Unknown' ? String(patient.dob) : ''
      });
    }
  }, [patient, isEditing]);

  const handleSave = async () => {
    const payload = {
      email: formData.email || undefined,
      phone: formData.phone || undefined,
      preferred_hours: formData.preferredHours || undefined,
      age: parseInt(formData.age) || undefined
    };

    try {
      await fetch(`${clinic.apiBase}/api/patients/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      await db.patients.update(id!, {
        email: formData.email,
        phone: formData.phone,
        preferredHours: formData.preferredHours,
        dob: formData.age || 'Unknown'
      });
    } catch (e) {
      console.error("Patch Failed", e);
    }
    setIsEditing(false);
  };

  if (!patient) return <div className="card card-pad-lg page">Loading patient…</div>;

  const isMissingData = !patient.email || !patient.phone || !patient.dob || patient.dob === 'Unknown';
  const initials = `${patient.firstName?.[0] || ''}${patient.lastName?.[0] || ''}`.toUpperCase();

  return (
    <div className="page" style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 1fr) 2fr', gap: '1.75rem', alignItems: 'start' }}>

      {/* Demographics */}
      <aside className="card card-pad-lg">
        {isMissingData && !isEditing && (
          <div style={{
            display: 'flex', gap: '0.625rem', alignItems: 'center', marginBottom: '1.5rem',
            padding: '0.75rem 1rem', borderRadius: 'var(--r-md)',
            background: 'var(--warn-tint)', border: '1px solid rgba(176, 124, 20, 0.22)', color: 'var(--warn)'
          }}>
            <AlertTriangle size={17} style={{ flexShrink: 0 }} />
            <span style={{ fontSize: '0.8125rem' }}>Profile incomplete — add the missing details.</span>
          </div>
        )}

        <div className="flex-between" style={{ marginBottom: '1.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.875rem', minWidth: 0 }}>
            <div style={{
              display: 'grid', placeItems: 'center', width: 52, height: 52, flexShrink: 0,
              borderRadius: 'var(--r-full)',
              background: 'linear-gradient(150deg, var(--navy-soft), var(--navy-deep))',
              color: 'var(--white)', fontWeight: 600, fontSize: '1rem',
              boxShadow: 'inset 0 0 0 1px rgba(198, 161, 91, 0.35)'
            }}>
              {initials || <User size={22} />}
            </div>
            <div style={{ minWidth: 0 }}>
              <h2 style={{ fontSize: '1.25rem' }}>{patient.firstName} {patient.lastName}</h2>
              <span style={{ fontSize: '0.75rem', color: 'var(--ink-300)', fontVariantNumeric: 'tabular-nums' }}>
                {patient.id.substring(0, 8)}
              </span>
            </div>
          </div>

          {!isEditing ? (
            <button className="icon-btn" onClick={() => setIsEditing(true)} aria-label="Edit profile"><Edit2 size={16} /></button>
          ) : (
            <div style={{ display: 'flex', gap: '0.25rem' }}>
              <button className="icon-btn" onClick={() => setIsEditing(false)} aria-label="Cancel"><X size={17} /></button>
              <button className="icon-btn" onClick={handleSave} aria-label="Save" style={{ color: 'var(--success)' }}><Save size={17} /></button>
            </div>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.875rem' }}>
          {isEditing ? (
            <>
              <input className="input" type="text" placeholder="Age" value={formData.age} onChange={e => setFormData({ ...formData, age: e.target.value })} />
              <input className="input" type="email" placeholder="Email address" value={formData.email} onChange={e => setFormData({ ...formData, email: e.target.value })} />
              <input className="input" type="tel" placeholder="Phone number" value={formData.phone} onChange={e => setFormData({ ...formData, phone: e.target.value })} />
              <input className="input" type="text" placeholder="Preferred hours" value={formData.preferredHours} onChange={e => setFormData({ ...formData, preferredHours: e.target.value })} />
            </>
          ) : (
            <>
              <Field icon={<User size={16} />} value={patient.dob !== 'Unknown' ? `${patient.dob} years old` : 'Age not recorded'} />
              <Field icon={<Phone size={16} />} value={patient.phone || 'Phone not recorded'} />
              <Field icon={<Mail size={16} />} value={patient.email || 'Email not recorded'} />
              <Field icon={<Clock size={16} />} value={patient.preferredHours || 'No time preference'} gold />
            </>
          )}
        </div>
      </aside>

      {/* Clinical history */}
      <section className="card card-pad-lg" style={{ display: 'flex', flexDirection: 'column' }}>
        <div className="flex-between" style={{ marginBottom: '1.5rem' }}>
          <div>
            <p className="eyebrow">{specialty.chartLabel}</p>
            <h2 style={{ marginTop: '0.25rem' }}>Clinical history</h2>
          </div>
          <span className="badge badge-blue">{visits.length} {visits.length === 1 ? specialty.encounterNoun : specialty.encounterNounPlural}</span>
        </div>

        {visits.length === 0 ? (
          <p className="empty-state">No notes cached on this device yet.</p>
        ) : (
          <div className="stagger" style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto' }}>
            {visits.map((visit, index) => (
              <article
                key={visit.id}
                className="card"
                style={{
                  padding: '1.25rem 1.5rem',
                  background: index === 0 ? 'var(--blue-mist)' : 'var(--white)',
                  borderColor: index === 0 ? 'rgba(47, 127, 209, 0.24)' : 'var(--line)'
                }}
              >
                <div className="flex-between" style={{ marginBottom: '0.875rem' }}>
                  <span className={`badge ${index === 0 ? 'badge-gold' : 'badge-blue'}`}>
                    {index === 0 ? `Latest ${specialty.encounterNoun}` : `${specialty.encounterNoun} −${index}`}
                  </span>
                  <span style={{ fontSize: '0.75rem', color: 'var(--ink-400)', fontVariantNumeric: 'tabular-nums' }}>
                    {new Date(visit.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}
                    {' · '}
                    {new Date(visit.date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                </div>

                <p
                  className="editable"
                  contentEditable
                  suppressContentEditableWarning
                  onBlur={async (e) => {
                    await db.visits.update(visit.id, { rawTranscript: e.currentTarget.textContent || "" });
                  }}
                  style={{ lineHeight: 1.7, fontSize: '0.9375rem', whiteSpace: 'pre-wrap', color: 'var(--ink-900)' }}
                >
                  {visit.rawTranscript}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function Field({ icon, value, gold }: { icon: ReactNode; value: string; gold?: boolean }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', color: 'var(--ink-700)', fontSize: '0.9375rem' }}>
      <span style={{ color: gold ? 'var(--gold-deep)' : 'var(--ink-300)', display: 'flex' }}>{icon}</span>
      {value}
    </div>
  );
}
