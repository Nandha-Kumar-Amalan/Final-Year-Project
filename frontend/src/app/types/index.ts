export type AlertLevel = 'HIGH' | 'MEDIUM' | 'LOW';

export interface AiAdvisory {
  message: string;
  safety_measures: string[];
}

export interface DetectionEvent {
  id: number;
  ts: string;
  animal: string;
  confidence: number;
  lat: number | null;
  lon: number | null;
  camera_lat: number | null;
  camera_lon: number | null;
  distance_m: number | null;
  bearing_deg: number | null;
  device_id: string;
  meta?: {
    ai_advisory?: AiAdvisory;
    location_source?: 'windows_live' | 'ip_fallback' | 'unavailable';
    location_refresh_ts?: string;
    location_accuracy_note?: string;
    location_warning?: string;
    image_url?: string | null;
  };
}

export interface VillageAlert {
  id: number | string;
  ts: string;
  animal: string;
  confidence: number;
  lat: number | null;
  lon: number | null;
  device_id: string;
  level: AlertLevel;
  message: string;
  safety_measures: string[];
  image_url?: string | null;
  meta?: {
    image_url?: string | null;
  };
  sms_pending?: boolean;
  sms_approved?: boolean;
  sms_sent_count?: number;
  sms_approved_at?: string | null;
  sms_approved_by?: string | null;
  sms_channel?: string | null;
  sms_last_sent_at?: string | null;
}

export interface StatsSummary {
  total_events: number;
  by_animal: Array<{ animal: string; c: number }>;
}

export interface ConfigValidation {
  twilio_ready: boolean;
  recipient_count: number;
  invalid_recipients: string[];
  warnings: string[];
}
