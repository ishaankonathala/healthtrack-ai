import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { AdvancedAnalytics } from '../api/client'

const axis = { fill: '#66766e', fontSize: 11 }
const tooltip = {
  border: '1px solid #dfe5dc',
  borderRadius: 10,
  background: '#ffffff',
  color: '#1c2d25',
  fontSize: 12,
  boxShadow: '0 8px 24px rgba(28, 45, 37, 0.12)',
}

export default function AdvancedAnalyticsCharts({ data }: { data: AdvancedAnalytics }) {
  const dateLabel = (value: string) => value.slice(5)
  return <div className="advanced-chart-grid">
    <section className="panel advanced-chart-panel"><div className="panel-kicker">Health trend</div><h2>{data.interval[0].toUpperCase() + data.interval.slice(1)} symptom severity</h2>
      {data.trend.length ? <div className="advanced-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={data.trend}><CartesianGrid stroke="#e3e9e1" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="period_start" tickFormatter={dateLabel} tick={axis} axisLine={{ stroke: '#dfe5dc' }} tickLine={false} /><YAxis domain={[0,10]} tick={axis} axisLine={false} tickLine={false} /><Tooltip labelFormatter={(label) => dateLabel(String(label))} contentStyle={tooltip} /><Legend verticalAlign="bottom" height={26} wrapperStyle={{ fontSize: 11, color: '#46584f' }} /><Line type="monotone" dataKey="average_severity" name="Average severity" stroke="#285b48" strokeWidth={2.6} dot={false} activeDot={{ r: 4, fill: '#285b48' }} /><Line type="monotone" dataKey="maximum_severity" name="Maximum severity" stroke="#ad8149" strokeWidth={1.8} strokeDasharray="5 4" dot={false} activeDot={{ r: 4, fill: '#ad8149' }} /></LineChart></ResponsiveContainer></div> : <p className="advanced-empty">No symptoms recorded in this date range.</p>}
    </section>
    <section className="panel advanced-chart-panel"><div className="panel-kicker">Symptom frequency</div><h2>Entries by category</h2>
      {data.category_frequency.length ? <div className="advanced-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={data.category_frequency} layout="vertical" margin={{ left: 8 }}><CartesianGrid stroke="#e3e9e1" strokeDasharray="3 5" horizontal={false} /><XAxis type="number" tick={axis} axisLine={{ stroke: '#dfe5dc' }} tickLine={false} /><YAxis type="category" dataKey="category" width={120} tick={axis} axisLine={false} tickLine={false} /><Tooltip contentStyle={tooltip} /><Bar dataKey="entry_count" name="Entries" fill="#64836d" radius={[0,4,4,0]} /></BarChart></ResponsiveContainer></div> : <p className="advanced-empty">Category counts will appear when symptom records are available.</p>}
    </section>
    <section className="panel advanced-chart-panel"><div className="panel-kicker">Category severity</div><h2>Average severity by category</h2>
      {data.category_severity.length ? <div className="advanced-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={data.category_severity} layout="vertical" margin={{ left: 8 }}><CartesianGrid stroke="#e3e9e1" strokeDasharray="3 5" horizontal={false} /><XAxis type="number" domain={[0,10]} tick={axis} axisLine={{ stroke: '#dfe5dc' }} tickLine={false} /><YAxis type="category" dataKey="category" width={120} tick={axis} axisLine={false} tickLine={false} /><Tooltip contentStyle={tooltip} /><Bar dataKey="average_severity" name="Average severity" fill="#147a73" radius={[0,4,4,0]} /></BarChart></ResponsiveContainer></div> : <p className="advanced-empty">Category severity will appear when symptom records are available.</p>}
    </section>
    <section className="panel advanced-chart-panel"><div className="panel-kicker">Sleep comparison</div><h2>Severity by sleep duration</h2>
      {data.severity_by_sleep_duration.length ? <ComparisonChart rows={data.severity_by_sleep_duration} /> : <p className="advanced-empty">No dates have both symptom and sleep records in this range.</p>}
    </section>
    <section className="panel advanced-chart-panel"><div className="panel-kicker">Mood comparison</div><h2>Severity by mood rating</h2>
      {data.severity_by_mood_rating.length ? <ComparisonChart rows={data.severity_by_mood_rating} /> : <p className="advanced-empty">No dates have both symptom and mood records in this range.</p>}
    </section>
  </div>
}

function ComparisonChart({ rows }: { rows: AdvancedAnalytics['severity_by_mood_rating'] }) {
  return <div className="advanced-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={rows}><CartesianGrid stroke="#e3e9e1" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="group" tick={axis} axisLine={{ stroke: '#dfe5dc' }} tickLine={false} /><YAxis domain={[0,10]} tick={axis} axisLine={false} tickLine={false} /><Tooltip contentStyle={tooltip} formatter={(value, name, item) => [Number(value).toFixed(2), `${String(name)} · ${item.payload.matching_symptom_entries} matched entries`]} /><Bar dataKey="average_severity" name="Average severity" fill="#788b68" radius={[4,4,0,0]} /></BarChart></ResponsiveContainer></div>
}
