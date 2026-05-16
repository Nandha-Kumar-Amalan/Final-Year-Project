import React from 'react';
import { BellRing, Home, RefreshCw, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router';
import { Button } from './ui/button';

interface VillageLayoutProps {
  children: React.ReactNode;
  onRefresh?: () => void;
}

export const VillageLayout: React.FC<VillageLayoutProps> = ({ children, onRefresh }) => {
  const navigate = useNavigate();

  return (
    <div className="forest-shell">
      <header className="sticky top-0 z-40 border-b border-emerald-900/20 top-ridge-soft text-white backdrop-blur">
        <div className="mx-auto max-w-6xl px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-white/15 border border-white/20 flex items-center justify-center text-white">
              <BellRing className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base md:text-lg font-semibold text-white">Village Safety Board</h1>
              <p className="text-xs text-emerald-100">Wild animal intrusion updates</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate('/')}
              className="border-white/35 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <Home className="h-4 w-4 mr-1" />
              Ranger UI
            </Button>
            <Button size="sm" onClick={onRefresh} className="bg-white text-emerald-900 hover:bg-emerald-50">
              <RefreshCw className="h-4 w-4 mr-1" />
              Refresh
            </Button>
          </div>
        </div>
        <div className="mx-auto max-w-6xl px-4 pb-3 text-xs text-emerald-100 flex items-center gap-1">
          <ShieldAlert className="h-4 w-4" />
          No login needed. Check latest alerts and follow listed safety actions.
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
};
