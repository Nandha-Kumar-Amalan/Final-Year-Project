import React, { useMemo, useState } from 'react';
import { Filter, RefreshCw } from 'lucide-react';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '../components/ui/table';
import { useDetections } from '../contexts/DetectionContext';

const fmtConf = (v: number) => (v <= 1 ? `${(v * 100).toFixed(1)}%` : `${v.toFixed(1)}%`);

export const HistoryPage: React.FC = () => {
  const { detections, loading, refreshData } = useDetections();
  const [animalFilter, setAnimalFilter] = useState<string>('all');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const animalOptions = useMemo(
    () => [...new Set(detections.map((d) => d.animal).filter(Boolean))].sort(),
    [detections]
  );

  const filtered = useMemo(() => {
    return detections.filter((d) => {
      if (animalFilter !== 'all' && d.animal !== animalFilter) return false;
      const dt = new Date(d.ts);
      if (startDate) {
        const s = new Date(`${startDate}T00:00:00`);
        if (dt < s) return false;
      }
      if (endDate) {
        const e = new Date(`${endDate}T23:59:59`);
        if (dt > e) return false;
      }
      return true;
    });
  }, [animalFilter, detections, endDate, startDate]);

  const clearFilters = () => {
    setAnimalFilter('all');
    setStartDate('');
    setEndDate('');
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Detection History</h1>
        <p className="text-gray-500 dark:text-gray-400">Historical event stream from backend</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Filter className="w-5 h-5" />
            Filters
          </CardTitle>
          <CardDescription>Filter by animal and date range</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="space-y-2">
              <Label>Animal</Label>
              <Select value={animalFilter} onValueChange={setAnimalFilter}>
                <SelectTrigger>
                  <SelectValue placeholder="All animals" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Animals</SelectItem>
                  {animalOptions.map((a) => (
                    <SelectItem key={a} value={a}>
                      {a}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>Start Date</Label>
              <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label>End Date</Label>
              <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label className="invisible">Actions</Label>
              <div className="flex gap-2">
                <Button variant="outline" className="flex-1" onClick={clearFilters}>
                  Clear
                </Button>
                <Button onClick={refreshData}>
                  <RefreshCw className="w-4 h-4" />
                </Button>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Event Records</CardTitle>
          <CardDescription>Showing {filtered.length} event(s)</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-gray-500">Loading detections...</div>
          ) : filtered.length === 0 ? (
            <div className="text-center py-8 text-gray-500">No detections found</div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Animal</TableHead>
                    <TableHead>Confidence</TableHead>
                    <TableHead>Snapshot</TableHead>
                    <TableHead>Animal Location</TableHead>
                    <TableHead>Camera Location</TableHead>
                    <TableHead>Distance/Bearing</TableHead>
                    <TableHead>Device</TableHead>
                    <TableHead>Time</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filtered.map((d) => (
                    <TableRow key={d.id}>
                      <TableCell className="font-medium">{d.animal}</TableCell>
                      <TableCell>
                        <Badge>{fmtConf(d.confidence)}</Badge>
                      </TableCell>
                      <TableCell>
                        {d.meta?.image_url ? (
                          <a href={d.meta.image_url} target="_blank" rel="noreferrer">
                            <img
                              src={d.meta.image_url}
                              alt={`snapshot-${d.id}`}
                              className="h-16 w-24 object-cover rounded-md border"
                              loading="lazy"
                            />
                          </a>
                        ) : (
                          <span className="text-xs text-muted-foreground">-</span>
                        )}
                      </TableCell>
                      <TableCell className="font-mono text-xs">{d.lat ?? '-'}, {d.lon ?? '-'}</TableCell>
                      <TableCell className="font-mono text-xs">{d.camera_lat ?? '-'}, {d.camera_lon ?? '-'}</TableCell>
                      <TableCell className="text-xs">{d.distance_m ?? '-'}m / {d.bearing_deg ?? '-'}</TableCell>
                      <TableCell>{d.device_id}</TableCell>
                      <TableCell>{new Date(d.ts).toLocaleString()}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
