import { useState, useEffect } from 'react';
import { Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Area, AreaChart } from 'recharts';
import { clinic } from '../config/specialty';
import { useToast } from '../ui/Toast';

export default function TrendsView() {
  const notify = useToast();
  const [trends, setTrends] = useState({ total_patients: 0, revenue: 0 });
  const [customQuery, setCustomQuery] = useState("");
  const [customData, setCustomData] = useState<Record<string, unknown>[] | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [chartMode, setChartMode] = useState<"week" | "month">("week");

  // NOTE: replace with the PostgreSQL-backed series once /api/trends returns a time axis.
  const chartData = chartMode === 'week'
    ? [
        { name: 'Mon', revenue: 12000 },
        { name: 'Tue', revenue: 19000 },
        { name: 'Wed', revenue: 15500 },
        { name: 'Thu', revenue: 24000 },
        { name: 'Fri', revenue: 29000 },
        { name: 'Sat', revenue: 33000 },
      ]
    : [
        { name: 'Week 1', revenue: 86000 },
        { name: 'Week 2', revenue: 94500 },
        { name: 'Week 3', revenue: 78000 },
        { name: 'Week 4', revenue: 112000 },
      ];

  useEffect(() => {
    fetch(`${clinic.apiBase}/api/trends`)
      .then(res => res.json())
      .then(data => setTrends(data))
      .catch(e => console.error(e));
  }, []);

  return (
    <div className="page" style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      <div>
        <p className="eyebrow">Practice intelligence</p>
        <h1 style={{ marginTop: '0.375rem' }}>Revenue analytics</h1>
      </div>

      <div className="stagger" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1.25rem' }}>
        <div className="stat">
          <p className="eyebrow">Patients on file</p>
          <div className="stat-value">{trends.total_patients}</div>
          <p className="stat-note">Across all time</p>
        </div>
        <div className="stat stat-success">
          <p className="eyebrow">Total collections</p>
          <div className="stat-value" style={{ color: 'var(--success)' }}>₹{trends.revenue.toLocaleString('en-IN')}</div>
          <p className="stat-note">Cash received</p>
        </div>
        <div className="stat stat-gold">
          <p className="eyebrow">Outstanding quotes</p>
          <div className="stat-value gold-text">₹0</div>
          <p className="stat-note">Quoted, not yet collected</p>
        </div>
      </div>

      <section className="card card-pad-lg" style={{ height: '420px', display: 'flex', flexDirection: 'column' }}>
        <div className="flex-between" style={{ marginBottom: '1.5rem' }}>
          <div>
            <p className="eyebrow">Revenue trajectory</p>
            <h2 style={{ marginTop: '0.25rem' }}>Collections in ₹</h2>
          </div>
          <div className="segmented">
            <button data-active={chartMode === 'week'} onClick={() => setChartMode('week')}>Week</button>
            <button data-active={chartMode === 'month'} onClick={() => setChartMode('month')}>Month</button>
          </div>
        </div>

        <div style={{ flex: 1, width: '100%' }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
              <defs>
                <linearGradient id="revFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--blue-bright)" stopOpacity={0.28} />
                  <stop offset="100%" stopColor="var(--blue-bright)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="4 6" stroke="var(--line)" vertical={false} />
              <XAxis dataKey="name" stroke="var(--ink-400)" fontSize={12} tickLine={false} axisLine={false} dy={8} />
              <YAxis stroke="var(--ink-400)" fontSize={12} tickLine={false} axisLine={false} tickFormatter={(val) => `₹${val / 1000}k`} />
              <Tooltip
                cursor={{ stroke: 'var(--blue-light)', strokeWidth: 1, strokeDasharray: '4 4' }}
                contentStyle={{
                  background: 'var(--white)',
                  borderRadius: 'var(--r-md)',
                  border: '1px solid var(--line)',
                  boxShadow: 'var(--shadow-lg)',
                  fontFamily: 'var(--font-sans)',
                  fontSize: '0.8125rem',
                }}
                formatter={(value) => [`₹${Number(value).toLocaleString('en-IN')}`, 'Collected']}
              />
              <Area type="monotone" dataKey="revenue" stroke="none" fill="url(#revFill)" />
              <Line
                type="monotone"
                dataKey="revenue"
                stroke="var(--navy)"
                strokeWidth={2.5}
                dot={{ r: 3, fill: 'var(--white)', stroke: 'var(--navy)', strokeWidth: 2 }}
                activeDot={{ r: 6, fill: 'var(--gold)', stroke: 'var(--white)', strokeWidth: 2 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card card-accent card-pad-lg">
        <p className="eyebrow">Ask in plain English</p>
        <h2 style={{ margin: '0.25rem 0 1.25rem' }}>Build a custom trend</h2>

        <div style={{ display: 'flex', gap: '0.75rem' }}>
          <input
            className="input"
            type="text"
            value={customQuery}
            onChange={(e) => setCustomQuery(e.target.value)}
            placeholder="e.g. revenue grouped by treatment type this quarter"
            onKeyDown={(e) => { if (e.key === 'Enter') void runQuery(); }}
          />
          <button className="btn btn-primary" disabled={isGenerating} onClick={() => void runQuery()}>
            {isGenerating ? 'Generating…' : 'Generate'}
          </button>
        </div>

        {customData && (
          <div style={{ marginTop: '1.5rem', background: 'var(--surface-sunken)', padding: '1.25rem', borderRadius: 'var(--r-md)', border: '1px solid var(--line)' }}>
            <p className="eyebrow" style={{ marginBottom: '0.75rem' }}>Result</p>
            <pre style={{ color: 'var(--navy)', overflowX: 'auto', fontSize: '0.8125rem', lineHeight: 1.6 }}>
              {JSON.stringify(customData, null, 2)}
            </pre>
          </div>
        )}
      </section>
    </div>
  );

  async function runQuery() {
    if (!customQuery.trim()) return;
    setCustomData(null);
    setIsGenerating(true);
    try {
      const res = await fetch(`${clinic.apiBase}/api/custom-trends`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: customQuery })
      });
      const d = await res.json();
      if (d.data) setCustomData(d.data);
      else notify(d.error || 'Could not build that trend.', 'error');
    } catch {
      notify('Analytics engine unreachable.', 'error');
    }
    setIsGenerating(false);
  }
}
