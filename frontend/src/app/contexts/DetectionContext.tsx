import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ConfigValidation, DetectionEvent, StatsSummary, VillageAlert } from '../types';

interface DetectionContextType {
  detections: DetectionEvent[];
  alerts: VillageAlert[];
  stats: StatsSummary;
  configValidation: ConfigValidation;
  lastSuccessAt: string | null;
  stale: boolean;
  loading: boolean;
  error: string | null;
  refreshData: () => Promise<void>;
  approveSmsAlert: (
    eventId: number | string,
    approver?: string
  ) => Promise<{
    ok: boolean;
    status: string;
    sms_sent_count?: number;
    sent_at?: string;
    sent_to?: string[];
    failed_to?: string[];
    errors?: Array<{ to: string; error: string }>;
  }>;
}

const DetectionContext = createContext<DetectionContextType | undefined>(undefined);

const EMPTY_STATS: StatsSummary = { total_events: 0, by_animal: [] };
const EMPTY_CONFIG: ConfigValidation = {
  twilio_ready: false,
  recipient_count: 0,
  invalid_recipients: [],
  warnings: [],
};

export const DetectionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [detections, setDetections] = useState<DetectionEvent[]>([]);
  const [alerts, setAlerts] = useState<VillageAlert[]>([]);
  const [stats, setStats] = useState<StatsSummary>(EMPTY_STATS);
  const [configValidation, setConfigValidation] = useState<ConfigValidation>(EMPTY_CONFIG);
  const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);
  const retryRef = useRef(0);
  const staleTimerRef = useRef<number | null>(null);

  const refreshData = useCallback(async () => {
    try {
      setError(null);
      const [eventsRes, statsRes, villageRes, configRes] = await Promise.all([
        fetch('/events?limit=300'),
        fetch('/stats'),
        fetch('/village-feed?limit=30'),
        fetch('/config/validation'),
      ]);

      if (!eventsRes.ok) throw new Error(`/events failed: ${eventsRes.status}`);
      if (!statsRes.ok) throw new Error(`/stats failed: ${statsRes.status}`);
      if (!villageRes.ok) throw new Error(`/village-feed failed: ${villageRes.status}`);
      if (!configRes.ok) throw new Error(`/config/validation failed: ${configRes.status}`);

      const eventsJson = await eventsRes.json();
      const statsJson = await statsRes.json();
      const villageJson = await villageRes.json();
      const configJson = await configRes.json();

      setDetections(Array.isArray(eventsJson?.events) ? eventsJson.events : []);
      setStats({
        total_events: Number(statsJson?.total_events || 0),
        by_animal: Array.isArray(statsJson?.by_animal) ? statsJson.by_animal : [],
      });
      setAlerts(Array.isArray(villageJson?.alerts) ? villageJson.alerts : []);
      setConfigValidation({
        twilio_ready: Boolean(configJson?.twilio_ready),
        recipient_count: Number(configJson?.recipient_count || 0),
        invalid_recipients: Array.isArray(configJson?.invalid_recipients) ? configJson.invalid_recipients : [],
        warnings: Array.isArray(configJson?.warnings) ? configJson.warnings : [],
      });
      setLastSuccessAt(new Date().toISOString());
      setStale(false);
      retryRef.current = 0;
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Failed to load backend data';
      setError(msg);
      console.error('DetectionContext refresh failed:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  const approveSmsAlert = useCallback(
    async (eventId: number | string, approver = 'ranger') => {
      const res = await fetch(`/alerts/${eventId}/approve-sms?approver=${encodeURIComponent(approver)}`, {
        method: 'POST',
      });
      if (!res.ok) {
        const txt = await res.text();
        throw new Error(txt || `approve-sms failed: ${res.status}`);
      }
      const data = await res.json();
      await refreshData();
      return data;
    },
    [refreshData]
  );

  useEffect(() => {
    const tick = async () => {
      await refreshData();
      const backoffMs = error ? Math.min(30000, 5000 * (2 ** Math.min(3, retryRef.current))) : 5000;
      if (error) retryRef.current += 1;
      timerRef.current = window.setTimeout(tick, backoffMs);
    };
    void tick();
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [refreshData, error]);

  useEffect(() => {
    if (staleTimerRef.current !== null) window.clearInterval(staleTimerRef.current);
    staleTimerRef.current = window.setInterval(() => {
      if (!lastSuccessAt) {
        setStale(true);
        return;
      }
      const ageMs = Date.now() - new Date(lastSuccessAt).getTime();
      setStale(ageMs > 20000);
    }, 1000);
    return () => {
      if (staleTimerRef.current !== null) window.clearInterval(staleTimerRef.current);
    };
  }, [lastSuccessAt]);

  return (
    <DetectionContext.Provider
      value={{
        detections,
        alerts,
        stats,
        configValidation,
        lastSuccessAt,
        stale,
        loading,
        error,
        refreshData,
        approveSmsAlert,
      }}
    >
      {children}
    </DetectionContext.Provider>
  );
};

export const useDetections = () => {
  const context = useContext(DetectionContext);
  if (!context) throw new Error('useDetections must be used within a DetectionProvider');
  return context;
};
