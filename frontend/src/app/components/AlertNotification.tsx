import React, { useEffect, useRef } from 'react';
import { useDetections } from '../contexts/DetectionContext';
import { Toaster } from './ui/sonner';
import { toast } from 'sonner';

export const AlertNotification: React.FC = () => {
  const { alerts } = useDetections();
  const seen = useRef<Set<string>>(new Set());

  useEffect(() => {
    alerts.forEach((a) => {
      const id = String(a.id);
      if (seen.current.has(id)) return;
      seen.current.add(id);
      if (a.level === 'HIGH') {
        toast.error(`High alert: ${a.animal}`, {
          description: `${a.lat ?? '-'}, ${a.lon ?? '-'} | ${new Date(a.ts).toLocaleTimeString()}`,
        });
      }
    });
  }, [alerts]);

  return <Toaster position="top-right" richColors />;
};
