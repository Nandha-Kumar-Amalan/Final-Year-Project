import React, { useEffect, useMemo } from 'react';
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';
import { Badge } from '../components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { useDetections } from '../contexts/DetectionContext';
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';
import 'leaflet/dist/leaflet.css';

const DefaultIcon = L.icon({
  iconUrl: icon,
  shadowUrl: iconShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});

L.Marker.prototype.options.icon = DefaultIcon;

const hashColor = (text: string) => {
  const palette = ['#1d4ed8', '#dc2626', '#d97706', '#059669', '#7c3aed', '#0f766e', '#9333ea', '#b45309'];
  let n = 0;
  for (let i = 0; i < text.length; i += 1) n = (n * 31 + text.charCodeAt(i)) >>> 0;
  return palette[n % palette.length];
};

const createAnimalIcon = (animal: string) =>
  L.divIcon({
    html: `<div style="background:${hashColor(animal)};width:30px;height:30px;border-radius:9999px;border:2px solid #fff;box-shadow:0 1px 6px rgba(0,0,0,.25)"></div>`,
    className: '',
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });

const cameraIcon = L.divIcon({
  html: `<div style="background:#111827;width:24px;height:24px;border-radius:6px;border:2px solid #fff;box-shadow:0 1px 6px rgba(0,0,0,.25)"></div>`,
  className: '',
  iconSize: [24, 24],
  iconAnchor: [12, 12],
});

const FitToData: React.FC<{ center: [number, number] }> = ({ center }) => {
  const map = useMap();
  useEffect(() => {
    map.setView(center, map.getZoom());
  }, [center, map]);
  return null;
};

const fmtConf = (v: number) => (v <= 1 ? `${(v * 100).toFixed(1)}%` : `${v.toFixed(1)}%`);

export const MapPage: React.FC = () => {
  const { detections, loading } = useDetections();
  const asNum = (v: unknown): number | null => {
    if (v === null || v === undefined) return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  };
  const rows = useMemo(
    () =>
      detections
        .map((d) => ({
          ...d,
          lat: asNum(d.lat),
          lon: asNum(d.lon),
          camera_lat: asNum(d.camera_lat),
          camera_lon: asNum(d.camera_lon),
        }))
        .filter((d) => (d.lat !== null && d.lon !== null) || (d.camera_lat !== null && d.camera_lon !== null)),
    [detections]
  );
  const unmappedCount = rows.filter((d) => d.camera_lat === null || d.camera_lon === null).length;
  const hasLiveSource = rows.some((d) => d.meta?.location_source === 'windows_live');
  const hasApproxSource = rows.some((d) => d.meta?.location_source === 'ip_fallback');
  const center: [number, number] = rows.length
    ? (rows[0].camera_lat !== null && rows[0].camera_lon !== null
        ? [rows[0].camera_lat as number, rows[0].camera_lon as number]
        : [rows[0].lat as number, rows[0].lon as number])
    : [12.9716, 77.5946];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white">Live Detection Map</h1>
        <p className="text-gray-500 dark:text-gray-400">Animal location with respect to camera location</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Detected Animals in Current Feed</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {[...new Set(rows.map((p) => p.animal))].map((animal) => (
            <Badge key={animal} style={{ backgroundColor: hashColor(animal) }}>
              {animal}
            </Badge>
          ))}
          <Badge variant="secondary">Camera marker: black square</Badge>
          <Badge variant="secondary">Animal marker: colored circle</Badge>
          {hasLiveSource && <Badge className="bg-green-600">LIVE source</Badge>}
          {hasApproxSource && <Badge variant="secondary">APPROX source</Badge>}
          {unmappedCount > 0 && <Badge variant="destructive">Unmapped camera rows: {unmappedCount}</Badge>}
          {rows.length === 0 && <span className="text-sm text-gray-500">No location points yet.</span>}
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          <div className="h-[620px] w-full rounded-lg overflow-hidden">
            {loading ? (
              <div className="h-full flex items-center justify-center bg-gray-100 dark:bg-gray-800 text-gray-500">
                Loading map...
              </div>
            ) : (
              <MapContainer center={center} zoom={13} scrollWheelZoom className="h-full w-full">
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <FitToData center={center} />
                {rows.map((d) => (
                  <React.Fragment key={d.id}>
                    {d.lat !== null && d.lon !== null && (
                      <Marker position={[d.lat, d.lon]} icon={createAnimalIcon(d.animal)}>
                        <Popup>
                          <div className="space-y-1 min-w-[220px]">
                            <p className="font-semibold">{d.animal} (Animal)</p>
                            <p className="text-sm">Confidence: {fmtConf(d.confidence)}</p>
                            <p className="text-sm">Time: {new Date(d.ts).toLocaleString()}</p>
                            <p className="text-sm">Device: {d.device_id}</p>
                            <p className="text-sm">Animal: {d.lat}, {d.lon}</p>
                            <p className="text-sm">Camera: {d.camera_lat ?? '-'}, {d.camera_lon ?? '-'}</p>
                            <p className="text-sm">
                              Source: {d.meta?.location_source || 'unknown'}
                              {d.meta?.location_accuracy_note ? ` (${d.meta.location_accuracy_note})` : ''}
                            </p>
                            <p className="text-sm">Distance/Bearing: {d.distance_m ?? '-'}m / {d.bearing_deg ?? '-'}</p>
                          </div>
                        </Popup>
                      </Marker>
                    )}
                    {d.camera_lat !== null && d.camera_lon !== null && (
                      <Marker position={[d.camera_lat, d.camera_lon]} icon={cameraIcon}>
                        <Popup>
                          <div className="space-y-1 min-w-[220px]">
                            <p className="font-semibold">Camera Location</p>
                            <p className="text-sm">Device: {d.device_id}</p>
                            <p className="text-sm">Camera: {d.camera_lat}, {d.camera_lon}</p>
                            <p className="text-sm">Source: {d.meta?.location_source || 'unknown'}</p>
                            <p className="text-sm">Detected: {d.animal}</p>
                          </div>
                        </Popup>
                      </Marker>
                    )}
                    {d.lat !== null && d.lon !== null && d.camera_lat !== null && d.camera_lon !== null && (
                      <Polyline
                        positions={[
                          [d.camera_lat, d.camera_lon],
                          [d.lat, d.lon],
                        ]}
                        pathOptions={{ color: hashColor(d.animal), weight: 3, opacity: 0.8 }}
                      />
                    )}
                  </React.Fragment>
                ))}
              </MapContainer>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
};
