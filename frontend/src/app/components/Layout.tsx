import React from 'react';
import { Button } from './ui/button';
import { Home, Map, History, BarChart3, Shield, Users } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router';

interface LayoutProps {
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();

  const navItems = [
    { path: '/', icon: Home, label: 'Dashboard' },
    { path: '/map', icon: Map, label: 'Live Map' },
    { path: '/history', icon: History, label: 'History' },
    { path: '/analytics', icon: BarChart3, label: 'Analytics' },
  ];

  return (
    <div className="forest-shell">
      {/* Top Navigation Bar */}
      <nav className="top-ridge text-white sticky top-0 z-50 shadow-lg">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            {/* Logo and Title */}
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-white/15 border border-white/20 rounded-lg flex items-center justify-center">
                <Shield className="w-6 h-6 text-white" />
              </div>
              <div>
                <h1 className="text-lg font-bold text-white">
                  Wildlife Intrusion Command
                </h1>
                <p className="text-xs text-emerald-100/90">
                  AI-Enabled Alert System
                </p>
              </div>
            </div>

            {/* Desktop Navigation */}
            <div className="hidden md:flex items-center space-x-2">
              {navItems.map((item) => {
                const Icon = item.icon;
                const isActive = location.pathname === item.path;
                return (
                  <Button
                    key={item.path}
                    variant={isActive ? 'secondary' : 'ghost'}
                    size="sm"
                    onClick={() => navigate(item.path)}
                    className={`flex items-center space-x-2 ${
                      isActive
                        ? 'bg-white text-emerald-900 hover:bg-white/95'
                        : 'text-emerald-50 hover:bg-white/15 hover:text-white'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </Button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate('/village')}
                className="border-white/35 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <Users className="w-4 h-4 mr-1" />
                Villagers UI
              </Button>
              <div className="status-chip bg-emerald-100 text-emerald-900">
                Live Backend
              </div>
            </div>
          </div>

          {/* Mobile Navigation */}
          <div className="md:hidden flex space-x-2 pb-3 overflow-x-auto">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Button
                  key={item.path}
                  variant={isActive ? 'secondary' : 'ghost'}
                  size="sm"
                  onClick={() => navigate(item.path)}
                  className={`flex items-center space-x-2 whitespace-nowrap ${
                    isActive
                      ? 'bg-white text-emerald-900 hover:bg-white/95'
                      : 'text-emerald-50 hover:bg-white/15 hover:text-white'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </Button>
              );
            })}
          </div>
        </div>
      </nav>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {children}
      </main>
    </div>
  );
};
