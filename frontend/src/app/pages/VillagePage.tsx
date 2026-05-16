import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CalendarDays,
  Clock3,
  Download,
  Filter,
  MapPin,
  PhoneCall,
  Search,
  ShieldCheck,
  Siren,
} from 'lucide-react';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { useDetections } from '../contexts/DetectionContext';
import { VillageLayout } from '../components/VillageLayout';

const levelStyle = (level: string) => {
  if (level === 'HIGH') return 'destructive' as const;
  if (level === 'MEDIUM') return 'secondary' as const;
  return 'default' as const;
};

const commonSafety = [
  'Do not crowd near the animal location.',
  'Keep children and elders indoors.',
  'Share this alert only with correct location details.',
];

const emergencyContacts = [
  { label: 'Forest Ranger Control', value: 'Local Forest Office Number', phone: '112' },
  { label: 'Village Emergency Team', value: 'Village Ward Officer', phone: '112' },
  { label: 'Medical Emergency', value: '108 (India)', phone: '108' },
  { label: 'Police Emergency', value: 'National Emergency', phone: '100' },
];

export const VillagePage: React.FC = () => {
  const { alerts, loading, error, refreshData } = useDetections();
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [levelFilter, setLevelFilter] = useState<'ALL' | 'HIGH' | 'MEDIUM' | 'LOW'>('ALL');
  const [animalFilter, setAnimalFilter] = useState('');

  const filteredAlerts = useMemo(() => {
    const fromTs = fromDate ? new Date(`${fromDate}T00:00:00`).getTime() : null;
    const toTs = toDate ? new Date(`${toDate}T23:59:59`).getTime() : null;
    const q = animalFilter.trim().toLowerCase();

    return alerts.filter((a) => {
      if (levelFilter !== 'ALL' && a.level !== levelFilter) return false;
      if (q && !(a.animal || '').toLowerCase().includes(q) && !(a.message || '').toLowerCase().includes(q)) {
        return false;
      }
      const ts = a.ts ? new Date(a.ts).getTime() : null;
      if (fromTs && ts && ts < fromTs) return false;
      if (toTs && ts && ts > toTs) return false;
      return true;
    });
  }, [alerts, fromDate, toDate, levelFilter, animalFilter]);

  const highCount = filteredAlerts.filter((a) => a.level === 'HIGH').length;
  const latest = filteredAlerts[0];
  const topAnimal = useMemo(() => {
    const c: Record<string, number> = {};
    filteredAlerts.forEach((a) => {
      c[a.animal] = (c[a.animal] || 0) + 1;
    });
    const sorted = Object.entries(c).sort((a, b) => b[1] - a[1]);
    return sorted[0]?.[0] || '-';
  }, [filteredAlerts]);

  const clearFilters = () => {
    setFromDate('');
    setToDate('');
    setLevelFilter('ALL');
    setAnimalFilter('');
  };

  const exportFilteredCsv = () => {
    const headers = ['id', 'time', 'animal', 'level', 'lat', 'lon', 'message'];
    const rows = filteredAlerts.map((a) => [
      String(a.id ?? ''),
      a.ts ? new Date(a.ts).toISOString() : '',
      a.animal || '',
      a.level || '',
      a.lat ?? '',
      a.lon ?? '',
      (a.message || '').replaceAll('"', '""'),
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.map((v) => `"${v}"`).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `village_alerts_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <VillageLayout onRefresh={refreshData}>
      <div className="space-y-5">
        <section>
          <Card className="border-amber-300">
            <CardHeader className="pb-3">
              <CardTitle className="text-amber-900 inline-flex items-center gap-2">
                <Filter className="h-5 w-5" />
                Calendar & Alert Filters
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
                <label className="text-sm text-amber-900">
                  From Date
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                    className="mt-1 w-full rounded-md border border-amber-200 px-3 py-2 text-sm bg-white"
                  />
                </label>
                <label className="text-sm text-amber-900">
                  To Date
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                    className="mt-1 w-full rounded-md border border-amber-200 px-3 py-2 text-sm bg-white"
                  />
                </label>
                <label className="text-sm text-amber-900">
                  Severity
                  <select
                    value={levelFilter}
                    onChange={(e) => setLevelFilter(e.target.value as 'ALL' | 'HIGH' | 'MEDIUM' | 'LOW')}
                    className="mt-1 w-full rounded-md border border-amber-200 px-3 py-2 text-sm bg-white"
                  >
                    <option value="ALL">All</option>
                    <option value="HIGH">High</option>
                    <option value="MEDIUM">Medium</option>
                    <option value="LOW">Low</option>
                  </select>
                </label>
                <label className="text-sm text-amber-900 md:col-span-2">
                  Animal / Keyword
                  <div className="mt-1 relative">
                    <Search className="w-4 h-4 absolute left-2.5 top-2.5 text-gray-500" />
                    <input
                      type="text"
                      value={animalFilter}
                      onChange={(e) => setAnimalFilter(e.target.value)}
                      placeholder="elephant, leopard, village road..."
                      className="w-full rounded-md border border-amber-200 pl-9 pr-3 py-2 text-sm bg-white"
                    />
                  </div>
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="sm" onClick={clearFilters}>
                  Reset Filters
                </Button>
                <Button size="sm" onClick={exportFilteredCsv}>
                  <Download className="w-4 h-4 mr-1" />
                  Export Filtered CSV
                </Button>
                <Badge variant="secondary">
                  <CalendarDays className="w-3 h-3 mr-1" />
                  Showing {filteredAlerts.length} alert(s)
                </Badge>
              </div>
            </CardContent>
          </Card>
        </section>

        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card className="border-amber-300">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-amber-900 flex items-center gap-2">
                <Siren className="h-4 w-4" />
                Active High Alerts
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-3xl font-bold text-red-700">{highCount}</p>
              <p className="text-xs text-amber-800 mt-1">Immediate caution required</p>
            </CardContent>
          </Card>
          <Card className="border-amber-300">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-amber-900 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4" />
                Most Reported Animal
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold text-amber-900">{topAnimal}</p>
              <p className="text-xs text-amber-800 mt-1">Based on current alert feed</p>
            </CardContent>
          </Card>
          <Card className="border-amber-300">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-amber-900 flex items-center gap-2">
                <Clock3 className="h-4 w-4" />
                Last Updated
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-lg font-semibold text-amber-900">
                {latest?.ts ? new Date(latest.ts).toLocaleString() : '-'}
              </p>
              <p className="text-xs text-amber-800 mt-1">Auto-refresh every few seconds</p>
            </CardContent>
          </Card>
        </section>

        {error && (
          <Card className="border-red-300">
            <CardContent className="py-4 text-red-700 text-sm">
              Could not load live alerts: {error}
            </CardContent>
          </Card>
        )}

        <section>
          <Card className="border-amber-300">
            <CardHeader>
              <CardTitle className="text-amber-900">Quick Safety Instructions (Always Follow)</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="list-disc pl-5 space-y-1 text-sm text-amber-900">
                {commonSafety.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </section>

        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
          <div className="xl:col-span-2 space-y-3">
            <h2 className="text-lg font-semibold text-amber-900">Live Alert Messages</h2>
            {loading && <p className="text-sm text-gray-600">Loading alerts...</p>}
            {!loading && filteredAlerts.length === 0 && (
              <Card>
                <CardContent className="py-8 text-center text-gray-600">
                  No alerts match your current filters.
                </CardContent>
              </Card>
            )}
            {filteredAlerts.map((a) => (
              <Card key={String(a.id)} className="border-amber-200">
                <CardHeader className="pb-3">
                  <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-2">
                    <CardTitle className="text-base text-gray-900">{a.message}</CardTitle>
                    <Badge variant={levelStyle(a.level)}>{a.level} ALERT</Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  {(a.image_url || a.meta?.image_url) && (
                    <div className="rounded-lg border border-amber-200 overflow-hidden bg-white">
                      <img
                        src={a.image_url ?? a.meta?.image_url ?? ''}
                        alt={`alert-${a.id}`}
                        className="w-full max-h-72 object-cover"
                        loading="lazy"
                      />
                    </div>
                  )}
                  <div className="text-sm text-gray-700 flex flex-wrap gap-x-5 gap-y-1">
                    <span className="inline-flex items-center gap-1">
                      <Clock3 className="w-4 h-4" />
                      {a.ts ? new Date(a.ts).toLocaleString() : '-'}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-4 h-4" />
                      {a.lat ?? '-'}, {a.lon ?? '-'}
                    </span>
                    <span>Animal: {a.animal || '-'}</span>
                  </div>
                  <div className="text-xs text-amber-800">
                    Alert ID: {a.id} | Confidence: {typeof a.confidence === 'number' ? a.confidence.toFixed(2) : '-'}
                  </div>
                  <div>
                    <p className="text-sm font-medium text-gray-900 mb-1 inline-flex items-center gap-1">
                      <ShieldCheck className="w-4 h-4" />
                      Recommended Actions (English)
                    </p>
                    <ul className="list-disc pl-5 text-sm text-gray-800 space-y-1">
                      {(a.safety_measures || []).map((step, idx) => (
                        <li key={idx}>{step}</li>
                      ))}
                    </ul>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="xl:sticky xl:top-24">
            <Card className="border-amber-300">
              <CardHeader>
                <CardTitle className="text-amber-900 inline-flex items-center gap-2">
                  <PhoneCall className="w-5 h-5" />
                  Helpline Menu
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-3">
                  {emergencyContacts.map((c) => (
                    <div key={c.label} className="rounded-lg border border-amber-200 bg-white p-3">
                      <p className="text-sm font-medium text-amber-900">{c.label}</p>
                      <p className="text-sm text-gray-700 mt-1">{c.value}</p>
                      <a
                        href={`tel:${c.phone}`}
                        className="mt-2 inline-flex items-center rounded-md bg-amber-600 text-white px-3 py-1.5 text-sm"
                      >
                        <PhoneCall className="w-4 h-4 mr-1" />
                        Call {c.phone}
                      </a>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </section>
      </div>
    </VillageLayout>
  );
};
