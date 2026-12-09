import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { DailySeverityPoint } from '../api/client'

export default function AnalyticsLineChart({
  data,
  formatDate,
}: {
  data: DailySeverityPoint[]
  formatDate: (date: string) => string
}) {
  return <div className="real-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={{ top: 18, right: 12, bottom: 2, left: -16 }}>
    <CartesianGrid stroke="#e3e9e1" strokeDasharray="3 5" vertical={false} />
    <XAxis dataKey="date" tickFormatter={formatDate} tick={{ fill: '#66766e', fontSize: 11 }} axisLine={{ stroke: '#dfe5dc' }} tickLine={false} minTickGap={22} />
    <YAxis domain={[0, 10]} ticks={[0, 2, 4, 6, 8, 10]} tick={{ fill: '#66766e', fontSize: 11 }} axisLine={false} tickLine={false} />
    <Tooltip
      labelFormatter={(label) => formatDate(String(label))}
      formatter={(value, _name, item) => [`${Number(value).toFixed(2)} / 10 · ${item.payload.entry_count} entr${item.payload.entry_count === 1 ? 'y' : 'ies'}`, 'Average severity']}
      contentStyle={{ border: '1px solid #dfe5dc', borderRadius: 10, background: '#ffffff', color: '#1c2d25', fontSize: 12, boxShadow: '0 8px 24px rgba(28,45,37,.12)' }}
      labelStyle={{ color: '#46584f', marginBottom: 4 }}
      itemStyle={{ color: '#285b48' }}
      cursor={{ stroke: 'rgba(40,91,72,.2)' }}
    />
    <Line type="monotone" dataKey="average_severity" name="Average severity" stroke="#285b48" strokeWidth={2.6} dot={{ r: 3.5, fill: '#ffffff', stroke: '#285b48', strokeWidth: 2 }} activeDot={{ r: 5, fill: '#285b48', stroke: '#ffffff', strokeWidth: 2 }} />
  </LineChart></ResponsiveContainer></div>
}
