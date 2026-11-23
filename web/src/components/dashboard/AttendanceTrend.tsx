import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatMonth } from '@/lib/format'

interface Point {
  month: string
  attendees: number
}

function TrendTooltip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="rounded-md border bg-popover px-2.5 py-1.5 text-xs shadow-sm">
      <p className="text-muted-foreground">{formatMonth(p.month)}</p>
      <p className="tabular font-medium">{p.attendees} unique attendees</p>
    </div>
  )
}

/** 6-month line of unique attendees. One series, so no legend; the title names it. */
export function AttendanceTrend({ data }: { data: Point[] }) {
  const summary = data.map((d) => `${formatMonth(d.month)} ${d.attendees}`).join(', ')
  return (
    <div className="h-56 w-full" role="img" aria-label={`Unique attendees per month: ${summary}`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis
            dataKey="month"
            tickFormatter={formatMonth}
            tickLine={false}
            axisLine={false}
            tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }}
            dy={6}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            width={40}
            tick={{ fill: 'var(--muted-foreground)', fontSize: 12 }}
          />
          <Tooltip content={<TrendTooltip />} cursor={{ stroke: 'var(--border)' }} isAnimationActive={false} />
          <Line
            type="monotone"
            dataKey="attendees"
            stroke="var(--chart-1)"
            strokeWidth={2}
            dot={{ r: 3, fill: 'var(--chart-1)', strokeWidth: 0 }}
            activeDot={{ r: 4, strokeWidth: 0 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
