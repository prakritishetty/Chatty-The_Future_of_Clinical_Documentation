import { useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useToast } from '../ui/Toast';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

export default function CalendarView() {
  const notify = useToast();
  const [currentDate, setCurrentDate] = useState(new Date());

  const appointments = useLiveQuery(() => db.appointments.toArray()) || [];

  const currentMonthDays = new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 0).getDate();
  const firstDayOfMonth = new Date(currentDate.getFullYear(), currentDate.getMonth(), 1).getDay();
  const todayStr = new Date().toISOString().split('T')[0];

  const prevMonth = () => setCurrentDate(new Date(currentDate.getFullYear(), currentDate.getMonth() - 1, 1));
  const nextMonth = () => setCurrentDate(new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 1));

  return (
    <div className="page" style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      <div className="flex-between">
        <div>
          <p className="eyebrow">Master schedule</p>
          <h1 style={{ marginTop: '0.375rem' }}>
            {currentDate.toLocaleDateString('default', { month: 'long', year: 'numeric' })}
          </h1>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <button className="icon-btn" onClick={prevMonth} aria-label="Previous month"><ChevronLeft size={18} /></button>
          <button className="btn btn-sm" onClick={() => setCurrentDate(new Date())}>Today</button>
          <button className="icon-btn" onClick={nextMonth} aria-label="Next month"><ChevronRight size={18} /></button>
        </div>
      </div>

      <div className="card card-pad">
        <div className="cal-grid" style={{ marginBottom: '0.25rem' }}>
          {WEEKDAYS.map(day => <div key={day} className="cal-head">{day}</div>)}
        </div>

        <div className="cal-grid">
          {Array.from({ length: firstDayOfMonth }).map((_, i) => (
            <div key={`empty-${i}`} className="cal-cell is-empty" />
          ))}

          {Array.from({ length: currentMonthDays }).map((_, i) => {
            const dayStr = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, '0')}-${String(i + 1).padStart(2, '0')}`;
            const daysEvents = appointments.filter(app => app.date === dayStr);

            return (
              <div key={i} className={`cal-cell ${dayStr === todayStr ? 'is-today' : ''}`}>
                <span className="cal-date">{i + 1}</span>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', overflowY: 'auto' }}>
                  {daysEvents.map(ev => (
                    <div
                      key={ev.id}
                      className="cal-event"
                      contentEditable
                      suppressContentEditableWarning
                      title="Edit as: Time - Name"
                      onBlur={async (e) => {
                        const parts = (e.currentTarget.textContent || "").split(' - ');
                        if (parts.length === 2) {
                          await db.appointments.update(ev.id, { time: parts[0].trim(), patientName: parts[1].trim() });
                        } else {
                          notify("Use the format “09:00 AM - John”", 'error');
                        }
                      }}
                    >
                      {ev.time} - {ev.patientName}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
