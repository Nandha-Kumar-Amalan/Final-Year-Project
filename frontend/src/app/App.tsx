import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router';
import { AlertNotification } from './components/AlertNotification';
import { Layout } from './components/Layout';
import { DetectionProvider } from './contexts/DetectionContext';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { DashboardPage } from './pages/DashboardPage';
import { HistoryPage } from './pages/HistoryPage';
import { MapPage } from './pages/MapPage';
import { VillagePage } from './pages/VillagePage';

export default function App() {
  return (
    <BrowserRouter>
      <DetectionProvider>
        <AlertNotification />
        <Routes>
          <Route
            path="/"
            element={
              <Layout>
                <DashboardPage />
              </Layout>
            }
          />
          <Route
            path="/map"
            element={
              <Layout>
                <MapPage />
              </Layout>
            }
          />
          <Route
            path="/history"
            element={
              <Layout>
                <HistoryPage />
              </Layout>
            }
          />
          <Route
            path="/analytics"
            element={
              <Layout>
                <AnalyticsPage />
              </Layout>
            }
          />
          <Route
            path="/village"
            element={<VillagePage />}
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </DetectionProvider>
    </BrowserRouter>
  );
}
