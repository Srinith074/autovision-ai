import React, { useState, useEffect, useCallback } from 'react';
import { Navbar } from './components/Navbar';
import { Sidebar, PageId } from './components/Sidebar';
import { DashboardPage } from './pages/DashboardPage';
import { DetectionPage } from './pages/DetectionPage';
import { ResultsPage } from './pages/ResultsPage';
import { AboutPage } from './pages/AboutPage';
import { api } from './services/api';
import { HealthStatus } from './types';
import { DetectionProvider } from './context/DetectionContext';
import { useDetection } from './context/useDetection';

const pageTitles: Record<PageId, string> = {
  dashboard: 'AutoVision AI Dashboard',
  detection: 'Vehicle Detection Pipeline',
  results: 'Detection Results & Download',
  about: 'About Project & Methodology',
};

function AppMain() {
  const [currentPage, setCurrentPageState] = useState<PageId>(() => {
    try {
      const saved = sessionStorage.getItem('autovision_active_page');
      if (saved && ['dashboard', 'detection', 'results', 'about'].includes(saved)) {
        return saved as PageId;
      }
    } catch {}
    return 'dashboard';
  });

  const setCurrentPage = useCallback((page: PageId) => {
    setCurrentPageState(page);
    try {
      sessionStorage.setItem('autovision_active_page', page);
    } catch {}
  }, []);

  const [isMobileNavOpen, setIsMobileNavOpen] = useState<boolean>(false);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [isBackendConnected, setIsBackendConnected] = useState<boolean>(false);

  const {
    activeSession,
    activeStatus,
    latestResult,
    isProcessing,
  } = useDetection();

  const checkHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
      setIsBackendConnected(true);
    } catch {
      setIsBackendConnected(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const run = async () => {
      try {
        const data = await api.getHealth();
        if (active) {
          setHealth(data);
          setIsBackendConnected(true);
        }
      } catch {
        if (active) {
          setIsBackendConnected(false);
        }
      }
    };
    const t = setTimeout(run, 0);
    const interval = setInterval(run, 10000);
    return () => {
      active = false;
      clearTimeout(t);
      clearInterval(interval);
    };
  }, []);

  return (
    <div className="flex min-h-screen bg-[#070b14] text-slate-100 antialiased selection:bg-cyan-500 selection:text-slate-950">
      {/* 4-Page Sidebar (Desktop sticky + Mobile slide-over drawer) */}
      <Sidebar
        currentPage={currentPage}
        onSelectPage={setCurrentPage}
        isMobileOpen={isMobileNavOpen}
        onCloseMobile={() => setIsMobileNavOpen(false)}
      />

      {/* Main View Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <Navbar
          pageTitle={pageTitles[currentPage]}
          health={health}
          isBackendConnected={isBackendConnected}
          onRefreshHealth={checkHealth}
          onNavigateToUpload={() => setCurrentPage('detection')}
          onOpenMobileNav={() => setIsMobileNavOpen(true)}
          isProcessing={isProcessing}
          progressPercent={activeStatus?.progress_percent || 0}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto w-full">
          {currentPage === 'dashboard' && (
            <DashboardPage
              latestResult={latestResult}
              onNavigateToDetection={() => setCurrentPage('detection')}
              onNavigateToResults={() => setCurrentPage('results')}
            />
          )}

          {currentPage === 'detection' && (
            <DetectionPage
              onNavigateToResults={() => setCurrentPage('results')}
            />
          )}

          {currentPage === 'results' && (
            <ResultsPage
              result={latestResult}
              sessionToken={activeSession?.sessionToken || null}
              onNavigateToDetection={() => setCurrentPage('detection')}
            />
          )}

          {currentPage === 'about' && <AboutPage />}
        </main>
      </div>
    </div>
  );
}

export function App() {
  return (
    <DetectionProvider>
      <AppMain />
    </DetectionProvider>
  );
}

export default App;
