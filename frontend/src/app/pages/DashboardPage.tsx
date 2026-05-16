import React from 'react';
import { AlertCircle, ArrowUpDown, Bell, Download, Filter, MapPin, Search, TrendingUp } from 'lucide-react';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/card';
import { useDetections } from '../contexts/DetectionContext';
import { toast } from 'sonner';

const fmtConf = (v: number) => (v <= 1 ? `${(v * 100).toFixed(1)}%` : `${v.toFixed(1)}%`);
const levelVariant = (level: string) =>
  level === 'HIGH' ? 'destructive' : level === 'MEDIUM' ? 'secondary' : 'default';
const levelRowBorder = (level: string) =>
  level === 'HIGH' ? 'border-l-red-500' : level === 'MEDIUM' ? 'border-l-amber-400' : 'border-l-emerald-500';
const fmtCoord = (v: number | null | undefined) => {
  if (typeof v !== 'number' || Number.isNaN(v)) return '-';
  return v.toFixed(5);
};
const fmtLatLon = (lat: number | null | undefined, lon: number | null | undefined) =>
  `${fmtCoord(lat)}, ${fmtCoord(lon)}`;
type SortKey = 'time' | 'animal' | 'confidence' | 'severity' | 'location' | 'device' | 'message' | 'sms_count';

export const DashboardPage: React.FC = () => {
  const { detections, alerts, stats, configValidation, lastSuccessAt, stale, loading, error, approveSmsAlert } = useDetections();
  const highAlerts = alerts.filter((a) => a.level === 'HIGH').length;
  const lastDetectionTs = detections[0]?.ts || null;
  const [sendingId, setSendingId] = React.useState<string | null>(null);
  const [levelFilter, setLevelFilter] = React.useState<'ALL' | 'HIGH' | 'MEDIUM' | 'LOW'>('ALL');
  const [animalQuery, setAnimalQuery] = React.useState('');
  const [deviceQuery, setDeviceQuery] = React.useState('');
  const [minConfidence, setMinConfidence] = React.useState('');
  const [pendingOnly, setPendingOnly] = React.useState(false);
  const [sortKey, setSortKey] = React.useState<SortKey>('time');
  const [sortDir, setSortDir] = React.useState<'asc' | 'desc'>('desc');
  const [rowsPerPage, setRowsPerPage] = React.useState(25);
  const [page, setPage] = React.useState(1);
  const [previewUrl, setPreviewUrl] = React.useState<string | null>(null);
  const [density, setDensity] = React.useState<'compact' | 'comfortable'>('compact');
  const cellPad = density === 'compact' ? 'py-1.5' : 'py-2.5';

  const filteredAlerts = React.useMemo(() => {
    const q = animalQuery.trim().toLowerCase();
    const dq = deviceQuery.trim().toLowerCase();
    const minConf = minConfidence.trim() === '' ? null : Number(minConfidence);
    return alerts.filter((a) => {
      if (levelFilter !== 'ALL' && a.level !== levelFilter) return false;
      if (pendingOnly && !(a.sms_pending && !a.sms_approved)) return false;
      if (q && !`${a.animal} ${a.message}`.toLowerCase().includes(q)) return false;
      if (dq && !(a.device_id || '').toLowerCase().includes(dq)) return false;
      if (minConf !== null) {
        if (Number.isNaN(minConf)) return false;
        if (typeof a.confidence !== 'number') return false;
        const confPct = a.confidence <= 1 ? a.confidence * 100 : a.confidence;
        if (confPct < minConf) return false;
      }
      return true;
    });
  }, [alerts, levelFilter, animalQuery, deviceQuery, minConfidence, pendingOnly]);

  const sortedAlerts = React.useMemo(() => {
    const severityRank: Record<string, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 };
    const dir = sortDir === 'asc' ? 1 : -1;
    const rows = [...filteredAlerts];
    rows.sort((a, b) => {
      let av: string | number = '';
      let bv: string | number = '';
      if (sortKey === 'time') {
        av = a.ts ? new Date(a.ts).getTime() : 0;
        bv = b.ts ? new Date(b.ts).getTime() : 0;
      } else if (sortKey === 'animal') {
        av = (a.animal || '').toLowerCase();
        bv = (b.animal || '').toLowerCase();
      } else if (sortKey === 'confidence') {
        av = typeof a.confidence === 'number' ? (a.confidence <= 1 ? a.confidence * 100 : a.confidence) : 0;
        bv = typeof b.confidence === 'number' ? (b.confidence <= 1 ? b.confidence * 100 : b.confidence) : 0;
      } else if (sortKey === 'severity') {
        av = severityRank[a.level] || 0;
        bv = severityRank[b.level] || 0;
      } else if (sortKey === 'location') {
        av = `${a.lat ?? ''},${a.lon ?? ''}`;
        bv = `${b.lat ?? ''},${b.lon ?? ''}`;
      } else if (sortKey === 'device') {
        av = (a.device_id || '').toLowerCase();
        bv = (b.device_id || '').toLowerCase();
      } else if (sortKey === 'sms_count') {
        av = Number(a.sms_sent_count || 0);
        bv = Number(b.sms_sent_count || 0);
      } else {
        av = (a.message || '').toLowerCase();
        bv = (b.message || '').toLowerCase();
      }
      if (av < bv) return -1 * dir;
      if (av > bv) return 1 * dir;
      return 0;
    });
    return rows;
  }, [filteredAlerts, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(sortedAlerts.length / rowsPerPage));
  const safePage = Math.min(page, totalPages);
  const startIdx = (safePage - 1) * rowsPerPage;
  const pagedAlerts = sortedAlerts.slice(startIdx, startIdx + rowsPerPage);

  React.useEffect(() => {
    setPage(1);
  }, [levelFilter, animalQuery, deviceQuery, minConfidence, pendingOnly, rowsPerPage, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
      return;
    }
    setSortKey(key);
    setSortDir(key === 'time' ? 'desc' : 'asc');
  };

  const exportCsv = () => {
    const headers = [
      'time',
      'animal',
      'confidence_pct',
      'severity',
      'lat',
      'lon',
      'device',
      'advisory',
      'sms_sent_count',
      'sms_pending',
      'sms_approved',
      'sms_last_sent_at',
    ];
    const lines = sortedAlerts.map((a) => {
      const conf = typeof a.confidence === 'number' ? (a.confidence <= 1 ? a.confidence * 100 : a.confidence) : '';
      const vals = [
        a.ts || '',
        a.animal || '',
        conf === '' ? '' : conf.toFixed(2),
        a.level || '',
        a.lat ?? '',
        a.lon ?? '',
        a.device_id || '',
        a.message || '',
        a.sms_sent_count ?? 0,
        a.sms_pending ? 'true' : 'false',
        a.sms_approved ? 'true' : 'false',
        a.sms_last_sent_at || '',
      ].map((v) => `"${String(v).replaceAll('"', '""')}"`);
      return vals.join(',');
    });
    const csv = [headers.join(','), ...lines].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ranger_alerts_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const resetFilters = () => {
    setLevelFilter('ALL');
    setAnimalQuery('');
    setDeviceQuery('');
    setMinConfidence('');
    setPendingOnly(false);
  };

  const sortLabel = (key: SortKey) => (sortKey === key ? (sortDir === 'asc' ? ' ↑' : ' ↓') : '');

  const onApproveSms = async (alertId: number | string) => {
    try {
      setSendingId(String(alertId));
      const result = await approveSmsAlert(alertId, 'ranger-console');
      const sent = result.sent_to?.length || 0;
      const failed = result.failed_to?.length || 0;
      if (failed > 0) {
        const firstErr = result.errors?.[0]?.error || 'Unknown delivery error';
        if (sent > 0) {
          toast.warning(`Alert sent to ${sent} recipient(s). ${failed} delivery failure(s): ${firstErr}`);
        } else {
          toast.error(`SMS failed for ${failed} number(s). ${firstErr}`);
        }
      } else {
        toast.success(`Alert sent to ${sent} recipient(s). Total sends: ${result.sms_sent_count ?? '-'}`);
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'SMS approval failed';
      toast.error(msg);
    } finally {
      setSendingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {previewUrl && (
        <div
          className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-6"
          onClick={() => setPreviewUrl(null)}
        >
          <div
            className="relative max-h-[90vh] max-w-[90vw]"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setPreviewUrl(null)}
              className="absolute -right-3 -top-3 rounded-full bg-white text-black px-2.5 py-1 text-sm font-semibold shadow"
              aria-label="Close image preview"
            >
              ✕
            </button>
            <img
              src={previewUrl}
              alt="Snapshot preview"
              className="max-h-[90vh] max-w-[90vw] rounded-md border bg-white object-contain"
            />
          </div>
        </div>
      )}
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Ranger Dashboard</h1>
        <p className="text-gray-500 dark:text-gray-400">Live data from FastAPI backend</p>
      </div>

      {error && (
        <Card className="border-red-300">
          <CardContent className="pt-6 text-red-700">Backend connection issue: {error}</CardContent>
        </Card>
      )}

      <Card className={stale ? 'border-amber-300' : ''}>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium">System Status</CardTitle>
          <CardDescription>Runtime connectivity and SMS configuration health</CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <p className="text-xs text-muted-foreground">Backend feed</p>
            <Badge variant={stale ? 'secondary' : 'default'}>{stale ? 'STALE' : 'LIVE'}</Badge>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Twilio config</p>
            <Badge variant={configValidation.twilio_ready ? 'default' : 'secondary'}>
              {configValidation.twilio_ready ? 'READY' : 'NOT READY'}
            </Badge>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Recipients</p>
            <p className="text-sm font-medium">{configValidation.recipient_count}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Last detection</p>
            <p className="text-sm">{lastDetectionTs ? new Date(lastDetectionTs).toLocaleString() : '-'}</p>
          </div>
          <div className="md:col-span-4">
            <p className="text-xs text-muted-foreground">
              Last successful refresh: {lastSuccessAt ? new Date(lastSuccessAt).toLocaleString() : 'never'}
            </p>
            {configValidation.warnings.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-xs text-amber-700">
                {configValidation.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            )}
            {configValidation.invalid_recipients.length > 0 && (
              <p className="mt-1 text-xs text-red-700">
                Invalid recipients: {configValidation.invalid_recipients.join(', ')}
              </p>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Events</CardTitle>
            <AlertCircle className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats.total_events}</div>
            <p className="text-xs text-muted-foreground">Stored detections</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Live Alerts</CardTitle>
            <Bell className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{alerts.length}</div>
            <p className="text-xs text-muted-foreground">Latest village feed entries</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">High Alerts</CardTitle>
            <TrendingUp className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{highAlerts}</div>
            <p className="text-xs text-muted-foreground">Current high severity alerts</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Top Animal</CardTitle>
            <MapPin className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats.by_animal[0]?.animal || '-'}</div>
            <p className="text-xs text-muted-foreground">{stats.by_animal[0]?.c || 0} events</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Filter className="h-4 w-4" />
            Quick Filters
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-6 gap-3">
          <div>
            <label className="text-xs text-muted-foreground">Severity</label>
            <select
              value={levelFilter}
              onChange={(e) => setLevelFilter(e.target.value as 'ALL' | 'HIGH' | 'MEDIUM' | 'LOW')}
              className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="ALL">All</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="text-xs text-muted-foreground">Animal / Advisory search</label>
            <div className="mt-1 relative">
              <Search className="h-4 w-4 absolute left-2.5 top-2.5 text-muted-foreground" />
              <input
                value={animalQuery}
                onChange={(e) => setAnimalQuery(e.target.value)}
                placeholder="elephant, boar, human..."
                className="w-full rounded-md border border-input bg-background pl-9 pr-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="text-xs text-muted-foreground">Device</label>
            <input
              value={deviceQuery}
              onChange={(e) => setDeviceQuery(e.target.value)}
              placeholder="laptop-cam-01"
              className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="text-xs text-muted-foreground">Min Confidence %</label>
            <input
              type="number"
              min={0}
              max={100}
              value={minConfidence}
              onChange={(e) => setMinConfidence(e.target.value)}
              placeholder="0-100"
              className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            />
          </div>
          <div className="flex items-end">
            <label className="inline-flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={pendingOnly}
                onChange={(e) => setPendingOnly(e.target.checked)}
                className="h-4 w-4"
              />
              Pending only
            </label>
          </div>
          <div className="md:col-span-6 flex flex-wrap items-center justify-between gap-3 border-t pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-muted-foreground">Rows per page</span>
              <select
                value={rowsPerPage}
                onChange={(e) => setRowsPerPage(Number(e.target.value))}
                className="rounded-md border border-input bg-background px-2 py-1 text-sm"
              >
                <option value={10}>10</option>
                <option value={25}>25</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
              <Button type="button" variant="outline" size="sm" onClick={resetFilters}>Reset</Button>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="secondary">Filtered rows: {sortedAlerts.length}</Badge>
              <Button type="button" size="sm" onClick={exportCsv}>
                <Download className="h-4 w-4 mr-1" />
                Export CSV
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:-mx-3">
        <Card>
          <CardHeader>
          <CardTitle>Live Ranger Alerts</CardTitle>
          <CardDescription>Unified view from `/village-feed`</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <div className="flex items-center gap-2">
              <span className={`inline-flex h-2 w-2 rounded-full ${stale ? 'bg-amber-400' : 'bg-emerald-500'}`} />
              <span>Backend {stale ? 'STALE' : 'LIVE'}</span>
              <span>•</span>
              <span>Last refresh: {lastSuccessAt ? new Date(lastSuccessAt).toLocaleTimeString() : 'never'}</span>
            </div>
            <div className="flex items-center gap-2">
              <span>Row density</span>
              <div className="inline-flex rounded-md border overflow-hidden">
                <button
                  type="button"
                  className={`px-2 py-1 ${density === 'compact' ? 'bg-muted font-semibold' : ''}`}
                  onClick={() => setDensity('compact')}
                >
                  Compact
                </button>
                <button
                  type="button"
                  className={`px-2 py-1 ${density === 'comfortable' ? 'bg-muted font-semibold' : ''}`}
                  onClick={() => setDensity('comfortable')}
                >
                  Comfortable
                </button>
              </div>
            </div>
          </div>
          {loading && <p className="text-gray-500">Loading...</p>}
          {!loading && sortedAlerts.length === 0 && <p className="text-gray-500">No alerts</p>}

            <div className="hidden lg:block overflow-x-auto overflow-y-auto max-h-[760px] rounded-md border">
              <table className="min-w-[1760px] w-max text-sm table-fixed border-separate border-spacing-0">
                <thead>
                  <tr className="text-left">
                    <th className="px-3 py-2 w-[70px] sticky top-0 left-0 z-30 bg-muted border-b">#</th>
                    <th className="px-3 py-2 w-[190px] sticky top-0 left-[70px] z-30 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('time')}>Time<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('time')}</button>
                    </th>
                    <th className="px-3 py-2 w-[90px] sticky top-0 left-[260px] z-30 bg-muted border-b">Snapshot</th>
                    <th className="px-3 py-2 w-[110px] sticky top-0 left-[350px] z-30 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('animal')}>Animal<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('animal')}</button>
                    </th>
                    <th className="px-3 py-2 w-[120px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('confidence')}>Confidence<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('confidence')}</button>
                    </th>
                    <th className="px-3 py-2 w-[120px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('severity')}>Severity<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('severity')}</button>
                    </th>
                    <th className="px-3 py-2 w-[280px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('location')}>Location<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('location')}</button>
                    </th>
                    <th className="px-3 py-2 w-[160px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('device')}>Device<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('device')}</button>
                    </th>
                    <th className="px-3 py-2 w-[430px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('message')}>AI Advisory<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('message')}</button>
                    </th>
                    <th className="px-3 py-2 w-[170px] sticky top-0 z-20 bg-muted border-b">
                      <button className="inline-flex items-center gap-1" onClick={() => toggleSort('sms_count')}>SMS Status<ArrowUpDown className="h-3.5 w-3.5" />{sortLabel('sms_count')}</button>
                    </th>
                    <th className="px-3 py-2 w-[190px] sticky top-0 z-20 bg-muted border-b">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {pagedAlerts.map((a, idx) => {
                    const imageUrl = a.image_url ?? a.meta?.image_url ?? null;
                    return (
                    <tr key={String(a.id)} className={`border-t border-l-4 align-top ${levelRowBorder(a.level)}`}>
                      <td className={`px-3 ${cellPad} whitespace-nowrap text-muted-foreground sticky left-0 z-20 bg-background`}>{startIdx + idx + 1}</td>
                      <td className={`px-3 ${cellPad} whitespace-nowrap sticky left-[70px] z-20 bg-background`}>{a.ts ? new Date(a.ts).toLocaleString() : '-'}</td>
                      <td className={`px-3 ${cellPad} sticky left-[260px] z-20 bg-background`}>
                        {imageUrl ? (
                          <button type="button" onClick={() => setPreviewUrl(imageUrl)} className="block">
                            <img
                              src={imageUrl}
                              alt={`snapshot-${a.id}`}
                              className="h-12 w-12 object-cover rounded-sm border-2 border-red-600"
                              loading="lazy"
                            />
                          </button>
                        ) : (
                          <span className="inline-flex h-12 w-12 items-center justify-center rounded-sm border-2 border-red-600 text-[10px] text-muted-foreground">
                            -
                          </span>
                        )}
                      </td>
                      <td className={`px-3 ${cellPad} font-medium whitespace-nowrap sticky left-[350px] z-20 bg-background`}>{a.animal || '-'}</td>
                      <td className={`px-3 ${cellPad} whitespace-nowrap`}>{typeof a.confidence === 'number' ? fmtConf(a.confidence) : '-'}</td>
                      <td className={`px-3 ${cellPad}`}>
                        <Badge variant={levelVariant(a.level)}>{a.level}</Badge>
                      </td>
                      <td className={`px-3 ${cellPad} whitespace-nowrap`} title={`${a.lat ?? '-'}, ${a.lon ?? '-'}`}>
                        {fmtLatLon(a.lat, a.lon)}
                      </td>
                      <td className={`px-3 ${cellPad} break-words`}>{a.device_id || '-'}</td>
                      <td className={`px-3 ${cellPad}`}>
                        <p className="line-clamp-3 break-words">{a.message || '-'}</p>
                      </td>
                      <td className={`px-3 ${cellPad}`}>
                        <div className="flex flex-col gap-1">
                          <Badge variant="secondary">Sent {a.sms_sent_count || 0} time(s)</Badge>
                          {a.sms_pending && !a.sms_approved && (
                            <span className="text-xs text-amber-700">Waiting approval</span>
                          )}
                          {a.sms_last_sent_at && (
                            <span className="text-xs text-muted-foreground">
                              Last: {new Date(a.sms_last_sent_at).toLocaleString()}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className={`px-3 ${cellPad} whitespace-nowrap`}>
                        <Button size="sm" onClick={() => onApproveSms(a.id)} disabled={sendingId === String(a.id)}>
                          {sendingId === String(a.id) ? 'Sending...' : a.sms_sent_count ? 'Send Again' : 'Approve & Send Alert'}
                        </Button>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="lg:hidden space-y-3 max-h-[760px] overflow-auto">
              {pagedAlerts.map((a) => (
                <div key={String(a.id)} className="p-3 rounded-lg border bg-gray-50 dark:bg-gray-900">
                  {(() => {
                    const imageUrl = a.image_url ?? a.meta?.image_url ?? null;
                    return (
                      <>
                  <div className="flex items-center justify-between gap-3">
                    <p className="font-semibold">{a.animal || '-'}</p>
                    <Badge variant={levelVariant(a.level)}>{a.level}</Badge>
                  </div>
                  <p className="text-xs text-gray-500 mt-1">{a.ts ? new Date(a.ts).toLocaleString() : '-'}</p>
                  <p className="text-xs text-gray-500 mt-1">Confidence: {typeof a.confidence === 'number' ? fmtConf(a.confidence) : '-'}</p>
                  <p className="text-xs text-gray-500 mt-1">Location: {a.lat ?? '-'}, {a.lon ?? '-'}</p>
                  <p className="text-xs text-gray-500 mt-1">Device: {a.device_id || '-'}</p>
                  <p className="text-sm mt-2">{a.message || '-'}</p>
                  {imageUrl && (
                    <div className="mt-2">
                      <button type="button" onClick={() => setPreviewUrl(imageUrl)} className="block w-full">
                        <img
                          src={imageUrl}
                          alt={`snapshot-${a.id}`}
                          className="w-full max-h-56 object-cover rounded-md border"
                          loading="lazy"
                        />
                      </button>
                    </div>
                  )}
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Badge variant="secondary">Sent {a.sms_sent_count || 0} time(s)</Badge>
                    {a.sms_pending && !a.sms_approved && (
                      <span className="text-xs text-amber-700">Waiting approval</span>
                    )}
                    {a.sms_last_sent_at && (
                      <span className="text-xs text-muted-foreground">
                        Last: {new Date(a.sms_last_sent_at).toLocaleString()}
                      </span>
                    )}
                  </div>
                  <div className="mt-2">
                    <Button size="sm" onClick={() => onApproveSms(a.id)} disabled={sendingId === String(a.id)}>
                      {sendingId === String(a.id) ? 'Sending...' : a.sms_sent_count ? 'Send Again' : 'Approve & Send Alert'}
                    </Button>
                  </div>
                      </>
                    );
                  })()}
                </div>
              ))}
            </div>

            {!loading && sortedAlerts.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
                <p className="text-xs text-muted-foreground">
                  Showing {startIdx + 1}-{Math.min(startIdx + rowsPerPage, sortedAlerts.length)} of {sortedAlerts.length}
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={safePage <= 1}
                  >
                    Prev
                  </Button>
                  <span className="text-sm">Page {safePage} / {totalPages}</span>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={safePage >= totalPages}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
