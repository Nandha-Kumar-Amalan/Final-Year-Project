import React, { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChartIcon, PieChartIcon, TrendingUp } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/card';
import { useDetections } from '../contexts/DetectionContext';

const palette = ['#2563eb', '#dc2626', '#d97706', '#059669', '#9333ea', '#0f766e', '#b45309', '#0ea5e9'];

export const AnalyticsPage: React.FC = () => {
  const { detections, stats, loading } = useDetections();

  const pieData = useMemo(
    () => stats.by_animal.map((x) => ({ name: x.animal, value: x.c })),
    [stats.by_animal]
  );

  const weeklyData = useMemo(() => {
    const days: Record<string, number> = {};
    for (let i = 6; i >= 0; i -= 1) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const k = d.toISOString().slice(0, 10);
      days[k] = 0;
    }
    detections.forEach((d) => {
      const key = new Date(d.ts).toISOString().slice(0, 10);
      if (key in days) days[key] += 1;
    });
    return Object.entries(days).map(([date, count]) => ({ date, count }));
  }, [detections]);

  const hotspot = useMemo(() => {
    const c: Record<string, number> = {};
    detections.forEach((d) => {
      if (d.lat === null || d.lon === null) return;
      const key = `${d.lat.toFixed(3)}, ${d.lon.toFixed(3)}`;
      c[key] = (c[key] || 0) + 1;
    });
    const entries = Object.entries(c).sort((a, b) => b[1] - a[1]);
    return entries[0] ? { location: entries[0][0], count: entries[0][1] } : null;
  }, [detections]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <p className="text-gray-500">Loading analytics...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Analytics Dashboard</h1>
        <p className="text-gray-500 dark:text-gray-400">Computed from backend `/events` and `/stats`</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Detections</CardTitle>
            <TrendingUp className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{stats.total_events}</div>
            <p className="text-xs text-muted-foreground">All time</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Animal Types</CardTitle>
            <PieChartIcon className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{pieData.length}</div>
            <p className="text-xs text-muted-foreground">Unique classes</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Most Active</CardTitle>
            <BarChartIcon className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{pieData[0]?.name || 'N/A'}</div>
            <p className="text-xs text-muted-foreground">{pieData[0]?.value || 0} detections</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Animal Distribution</CardTitle>
            <CardDescription>By class</CardDescription>
          </CardHeader>
          <CardContent>
            {pieData.length === 0 ? (
              <div className="h-80 flex items-center justify-center text-gray-500">No data available</div>
            ) : (
              <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" outerRadius={85} dataKey="value" label>
                    {pieData.map((_, idx) => (
                      <Cell key={idx} fill={palette[idx % palette.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Detection Count by Animal</CardTitle>
            <CardDescription>Top counts</CardDescription>
          </CardHeader>
          <CardContent>
            {pieData.length === 0 ? (
              <div className="h-80 flex items-center justify-center text-gray-500">No data available</div>
            ) : (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={pieData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="value" fill="#16a34a" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Weekly Trend</CardTitle>
          <CardDescription>Last 7 days</CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={weeklyData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { weekday: 'short' })} />
              <YAxis />
              <Tooltip labelFormatter={(v) => new Date(String(v)).toLocaleDateString()} />
              <Legend />
              <Line type="monotone" dataKey="count" stroke="#16a34a" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      {hotspot && (
        <Card>
          <CardHeader>
            <CardTitle>Most Active Approx Location</CardTitle>
            <CardDescription>Rounded to 3 decimals</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-center p-4">
              <p className="text-2xl font-mono font-bold text-green-700">{hotspot.location}</p>
              <p className="text-gray-500 mt-1">{hotspot.count} detections</p>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
};
