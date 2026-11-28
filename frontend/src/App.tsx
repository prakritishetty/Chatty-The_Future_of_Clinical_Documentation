import { useEffect, useState } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { Users, CalendarDays, TrendingUp, ArrowUpRight, Check, Circle, Quote } from 'lucide-react';
import { db, seedInitialData } from './db';
import { useLiveQuery } from 'dexie-react-hooks';
import './index.css';
import VoiceButton from './VoiceButton';
import { useNavigate } from 'react-router-dom';
import PatientDetailView from './views/Patients';
import PatientsDirectory from './views/PatientsDirectory';
import CalendarView from './views/Calendar';
import TrendsView from './views/Trends';
import { clinic, specialty } from './config/specialty';
import { useToast } from './ui/Toast';

const API = clinic.apiBase;

// --- Helper Components ---

const SyncStatus = () => {
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [lastSynced] = useState(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));

  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  return (
    <div className="status-chip" title={`Last sync ${lastSynced}`}>
      <span className={`status-dot ${isOnline ? 'live' : 'offline'}`} />
      <span className="status-label">{isOnline ? 'Edge sync active' : 'Offline mode'}</span>
      <span className="status-time muted">· {lastSynced}</span>
    </div>
  );
};

const ThoughtOfTheDay = () => {
  const [quote, setQuote] = useState("Precision is not just a habit, it's an art.");

  useEffect(() => {
    fetch('https://api.api-ninjas.com/v2/quoteoftheday', {
      headers: { 'X-Api-Key': '5vL0EC3ovdzvFqaWKyoYHd80Gc2MT0Q7sKRoyuSN' }
    })
      .then(res => res.json())
      .then(data => {
        if (data && data.length > 0) setQuote(`${data[0].quote} — ${data[0].author}`);
      })
      .catch(() => { /* keep the fallback */ });
  }, []);

  return (
    <div className="card card-accent" style={{ padding: '1.25rem 2rem', marginBottom: '1.75rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
      <Quote size={18} color="var(--gold)" style={{ flexShrink: 0 }} />
      <p style={{ fontFamily: 'var(--font-display)', fontSize: '1.0625rem', fontStyle: 'italic', color: 'var(--navy)', margin: 0 }}>
        {quote}
      </p>
    </div>
  );
};

// --- Page Views ---

const HomeView = () => {
  const today = new Date().toISOString().split('T')[0];

  const appointments = useLiveQuery(() => db.appointments.where('date').equals(today).toArray()) || [];
  const reminders = useLiveQuery(() => db.reminders.toArray()) || [];

  const [trends, setTrends] = useState({ total_patients: 0, revenue: 0 });
  useEffect(() => {
    fetch(`${API}/api/trends`)
      .then(res => res.json())
      .then(data => setTrends(data))
      .catch(e => console.error(e));
  }, []);

  const greeting = (() => {
    const h = new Date().getHours();
    if (h < 12) return 'Good morning';
    if (h < 17) return 'Good afternoon';
    return 'Good evening';
  })();

  return (
    <div className="page">
      <ThoughtOfTheDay />

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.15fr) minmax(0, 1fr)', gap: '1.75rem', alignItems: 'start' }}>

        {/* Left column: what needs doing today */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
          <section className="card card-pad">
            <div className="flex-between" style={{ marginBottom: '1.25rem' }}>
              <div>
                <p className="eyebrow">Today · {new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })}</p>
                <h2 style={{ marginTop: '0.25rem' }}>Schedule</h2>
              </div>
              <span className="badge badge-blue">{appointments.length} booked</span>
            </div>

            {appointments.length === 0 ? (
              <p className="empty-state">Nothing on the books yet. Say “book Meera at 4 pm tomorrow”.</p>
            ) : (
              <div className="stagger" style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                {appointments.map(app => (
                  <div key={app.id} className="row">
                    <span className="row-time">{app.time}</span>
                    <span style={{ flex: 1, fontWeight: 500, color: 'var(--ink-900)' }}>{app.patientName}</span>
                    <span className="badge badge-gold">{app.type}</span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="card card-pad">
            <div className="flex-between" style={{ marginBottom: '1.25rem' }}>
              <h2>Reminders</h2>
              <span className="badge badge-blue">{reminders.length} open</span>
            </div>

            {reminders.length === 0 ? (
              <p className="empty-state">All clear.</p>
            ) : (
              <div className="stagger" style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                {reminders.map(rem => (
                  <div key={rem.id} className="row">
                    <button
                      className="icon-btn"
                      aria-label="Complete reminder"
                      onClick={() => db.reminders.delete(rem.id)}
                      style={{ width: 26, height: 26 }}
                    >
                      {rem.isCompleted ? <Check size={15} color="var(--success)" /> : <Circle size={15} />}
                    </button>
                    <span
                      className="editable"
                      contentEditable
                      suppressContentEditableWarning
                      onBlur={async (e) => {
                        await db.reminders.update(rem.id, { text: e.currentTarget.textContent || '' });
                      }}
                      style={{ flex: 1, color: 'var(--ink-900)' }}
                    >
                      {rem.text}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Right column: the numbers */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <section className="card card-navy card-pad">
            <div className="flex-between" style={{ marginBottom: '1.5rem' }}>
              <div>
                <p className="eyebrow">{greeting}, Doctor</p>
                <h2 style={{ marginTop: '0.25rem' }}>This week at a glance</h2>
              </div>
              <Link to="/trends" style={{ color: 'var(--gold)', fontSize: '0.8125rem', fontWeight: 500, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                Analytics <ArrowUpRight size={14} />
              </Link>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
              <div>
                <p className="eyebrow">Patients on file</p>
                <div className="stat-value">{trends.total_patients}</div>
                <p className="stat-note">Live edge tracker</p>
              </div>
              <div>
                <p className="eyebrow">Collected</p>
                <div className="stat-value" style={{ color: 'var(--gold)' }}>₹{trends.revenue.toLocaleString('en-IN')}</div>
                <p className="stat-note">Cumulative gross</p>
              </div>
            </div>
          </section>

          <section className="card card-pad">
            <p className="eyebrow" style={{ marginBottom: '0.875rem' }}>Try saying</p>
            <div className="stagger" style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {specialty.sampleCommands.map(cmd => (
                <div key={cmd} style={{ fontSize: '0.875rem', color: 'var(--ink-500)', padding: '0.625rem 0.875rem', background: 'var(--blue-mist)', borderRadius: 'var(--r-md)', border: '1px solid var(--line)' }}>
                  “{cmd}”
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};

const NAV_ITEMS = [
  { to: '/patients', label: 'Patients', Icon: Users },
  { to: '/calendar', label: 'Calendar', Icon: CalendarDays },
  { to: '/trends', label: 'Trends', Icon: TrendingUp },
];


// --- Main App Registration ---

function App() {
  const navigate = useNavigate();
  const location = useLocation();
  const notify = useToast();
  const [assistantMessage, setAssistantMessage] = useState<string | null>(null);
  const [editedTranscript, setEditedTranscript] = useState<string>("");
  const [assistantIntent, setAssistantIntent] = useState<string | null>(null);
  const [ragAnswer, setRagAnswer] = useState<string | null>(null);
  const [currentPatientId, setCurrentPatientId] = useState<string | null>(null);

  useEffect(() => {
    seedInitialData();
    async function syncFromCloud() {
      try {
        const res = await fetch(`${API}/api/patients`);
        if (res.ok) {
          const data = await res.json();
          for (const p of data.patients) {
            await db.patients.put({
              id: p.id,
              firstName: p.first_name,
              lastName: p.last_name,
              dob: p.age ? String(p.age) : 'Unknown',
              lastVisitDate: new Date().toISOString(),
              status: 'synced',
              email: p.email,
              phone: p.phone,
              preferredHours: p.preferred_hours
            });
          }
        }
      } catch (e) {
        console.log("Cloud sync failed on boot.", e);
      }
    }
    syncFromCloud();
  }, []);

  const dismissSheet = () => {
    setAssistantMessage(null);
    setAssistantIntent(null);
    setRagAnswer(null);
    setEditedTranscript("");
    window.speechSynthesis.cancel();
  };

  return (

    <div className="app-container">

      {/* Header */}
      <header className="app-header">
        <div className="brand">
          <div className="brand-mark">{specialty.glyph}</div>
          <div style={{ minWidth: 0 }}>
            <div className="brand-name">{clinic.name}</div>
            <div className="brand-sub">{specialty.label}</div>
          </div>
        </div>

        <nav className="nav">
          {NAV_ITEMS.map(({ to, label, Icon }) => (
            <Link
              key={to}
              to={to}
              className="nav-link"
              data-active={location.pathname.startsWith(to)}
            >
              <Icon size={16} /> <span className="nav-label">{label}</span>
            </Link>
          ))}
          <div className="divider-v" style={{ margin: '0 0.5rem' }} />
          <SyncStatus />
        </nav>
      </header>

      {/* Content Area */}
      <main style={{ flex: 1 }}>
        <Routes>
          <Route path="/" element={<HomeView />} />
          <Route path="/patients" element={<PatientsDirectory />} />
          <Route path="/patients/:id" element={<PatientDetailView />} />
          <Route path="/calendar" element={<CalendarView />} />
          <Route path="/trends" element={<TrendsView />} />
        </Routes>
      </main>

      {/* Scenario A: draft capture (note / reminder / appointment / payment) */}
      {assistantMessage && (assistantIntent === 'update' || assistantIntent === 'reminder' || assistantIntent === 'calendar' || assistantIntent === 'finance') && (
        <>
          <div className="sheet-scrim" onClick={dismissSheet} />
          <div className="sheet">
            <div className="sheet-head">
              <span className="badge badge-success">Draft captured</span>
              <span className="eyebrow">{assistantIntent}</span>
            </div>

            <textarea
              autoFocus
              className="textarea"
              value={editedTranscript}
              onChange={(e) => setEditedTranscript(e.target.value)}
            />

            <div className="sheet-actions">
              <button
                className="btn btn-primary"
                style={{ flex: 1 }}
                onClick={async () => {
                  const finalTranscript = editedTranscript || assistantMessage;
                  const resolvedUUID = currentPatientId || "11111111-1111-1111-1111-111111111111";

                  if (assistantIntent === 'reminder') {
                    await db.reminders.add({ id: crypto.randomUUID(), text: finalTranscript, isCompleted: false });
                    dismissSheet();
                    notify('Reminder saved', 'success');
                    return;
                  }

                  if (assistantIntent === 'calendar') {
                    await db.appointments.add({
                      id: crypto.randomUUID(),
                      patientName: "Patient Booking",
                      date: new Date().toISOString().split('T')[0],
                      time: "TBD",
                      type: finalTranscript
                    });
                    dismissSheet();
                    notify('Appointment booked', 'success');
                    return;
                  }

                  try {
                    await db.visits.add({ id: crypto.randomUUID(), patientId: resolvedUUID, date: new Date().toISOString(), rawTranscript: finalTranscript, isSynced: false });
                    await fetch(`${API}/api/sync`, {
                      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ patient_id: resolvedUUID, raw_transcript: finalTranscript })
                    });
                    notify('Synced to cloud vault · financials updated', 'success');
                  } catch {
                    notify('Could not save. Kept on this device.', 'error');
                  }

                  dismissSheet();
                }}
              >
                Approve &amp; save
              </button>

              <button className="btn btn-danger" onClick={dismissSheet}>Discard</button>
            </div>
          </div>
        </>
      )}

      {/* Scenario B: clinical question */}
      {assistantMessage && assistantIntent === 'query' && (
        <>
          <div className="sheet-scrim" onClick={dismissSheet} />
          <div className="sheet">
            <div className="sheet-head">
              <span className="badge badge-gold">Clinical query</span>
            </div>

            <textarea
              autoFocus
              className="textarea"
              style={{ minHeight: '68px' }}
              value={editedTranscript || assistantMessage || ""}
              onChange={(e) => setEditedTranscript(e.target.value)}
            />

            {!ragAnswer ? (
              <div className="sheet-actions">
                <button
                  className="btn btn-blue btn-block"
                  onClick={async () => {
                    const finalQuestion = editedTranscript || assistantMessage;
                    setRagAnswer("Searching clinical memory…");

                    try {
                      const payload = (currentPatientId && currentPatientId !== "global")
                        ? { question: finalQuestion, patient_id: currentPatientId }
                        : { question: finalQuestion };

                      const res = await fetch(`${API}/api/ask`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                      });
                      const data = await res.json();
                      setRagAnswer(data.answer);
                      window.speechSynthesis.speak(new SpeechSynthesisUtterance(data.answer));
                    } catch {
                      setRagAnswer("Could not reach the reasoning engine.");
                    }
                  }}
                >
                  Search patient history
                </button>
              </div>
            ) : (
              <div style={{ marginTop: '1.25rem', padding: '1.25rem', background: 'var(--blue-mist)', border: '1px solid var(--line)', borderRadius: 'var(--r-md)' }}>
                <p className="eyebrow" style={{ marginBottom: '0.5rem' }}>Answer</p>
                <p style={{ color: 'var(--ink-900)', lineHeight: 1.65, fontSize: '1rem' }}>{ragAnswer}</p>
              </div>
            )}

            <div className="sheet-actions">
              <button className="btn btn-ghost btn-block" onClick={dismissSheet}>Dismiss</button>
            </div>
          </div>
        </>
      )}

      {/* Global command dock */}
      <div className="command-dock">
        <VoiceButton
          onTranscript={async (text, intent, patientId, patientName, reason, calculatedDate) => {
            setAssistantMessage(text);
            setEditedTranscript(text);
            setAssistantIntent(intent);


            const finalDate = calculatedDate || new Date().toISOString().split('T')[0];
            const finalReason = reason || "Unspecified";

            if (intent === 'reminder') {
              await db.reminders.add({
                id: crypto.randomUUID(),
                text: finalReason,
                isCompleted: false
              });
              notify(`Reminder set — ${finalReason}`, 'success');
              setAssistantIntent(null);
              return;
            }

            if (intent === 'calendar') {
              await db.appointments.add({
                id: crypto.randomUUID(),
                patientName: patientName || "Unknown Patient",
                date: finalDate,
                time: "TBD",
                type: finalReason
              });
              notify(`Booked ${patientName || 'patient'} on ${finalDate}`, 'success');
              setAssistantIntent(null);
              return;
            }

            if (intent === 'finance') {
              const rawAmountMatch = text.match(/₹\s?\d[\d,]*|\brs\.?\s?\d[\d,]*|\d[\d,]*\s*rupees/i);
              const amount = rawAmountMatch ? rawAmountMatch[0] : "unspecified amount";
              notify(`Payment noted for ${patientName || 'patient'} — ${amount}`, 'gold');
              setAssistantIntent(null);
              return;
            }

            // Cache the discovered patient on the edge device
            let finalPatientId = patientId;

            if (patientId && patientName && patientName.toLowerCase() !== "null") {
              setCurrentPatientId(patientId);
              const firstName = patientName.split(" ")[0] || "Unknown";
              const lastName = patientName.split(" ").slice(1).join(" ") || "";

              await db.patients.put({
                id: patientId,
                firstName: firstName,
                lastName: lastName,
                dob: "Unknown",
                lastVisitDate: new Date().toISOString(),
                status: "new"
              });
            } else {
              finalPatientId = "global";
              setCurrentPatientId(null);
            }

            // Navigate based on what the router deduced
            if (intent === 'update' && finalPatientId && finalPatientId !== "global") {
              navigate(`/patients/${finalPatientId}`);
            } else if (intent === 'query' && finalPatientId && finalPatientId !== "global") {
              navigate(`/patients/${finalPatientId}?tab=history`);
            } else if ((intent === 'query' || intent === 'update') && finalPatientId === "global") {
              navigate(`/patients`);
            } else if (intent === 'none') {
              notify("I didn't catch that. Try rephrasing.", 'error');
              dismissSheet();
              navigate(`/`);
              return;
            }
          }}
        />
      </div>
    </div>
  );
}

export default App;
