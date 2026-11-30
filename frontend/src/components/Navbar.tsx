import React from 'react';
import { Cpu, RefreshCw, Upload, Menu } from 'lucide-react';
import { HealthStatus } from '../types';

interface NavbarProps {
  pageTitle: string;
  health: HealthStatus | null;
  isBackendConnected: boolean;
  onRefreshHealth: () => void;
  onNavigateToUpload: () => void;
  onOpenMobileNav: () => void;
  isProcessing?: boolean;
  progressPercent?: number;
}

export const Navbar: React.FC<NavbarProps> = ({
  pageTitle,
  health,
  isBackendConnected,
  onRefreshHealth,
  onNavigateToUpload,
  onOpenMobileNav,
  isProcessing = false,
  progressPercent = 0,
}) => {
  return (
    <header className="h-16 border-b border-slate-800 bg-[#090d16]/90 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between sticky top-0 z-40">
      <div className="flex items-center gap-3">
        {/* Mobile Drawer Hamburger Button */}
        <button
          onClick={onOpenMobileNav}
          aria-label="Open navigation menu"
          className="lg:hidden p-2 text-slate-400 hover:text-white rounded-lg hover:bg-slate-800/60 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        >
          <Menu className="w-5 h-5" />
        </button>

        <h1 className="text-sm sm:text-base font-bold text-white flex items-center gap-2 m-0 tracking-tight">
          <span>{pageTitle}</span>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 font-mono">
            YOLOv8
          </span>
        </h1>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Active Processing Indicator */}
        {isProcessing && (
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-cyan-500/15 border border-cyan-500/30 text-cyan-300 text-xs font-mono animate-pulse">
            <RefreshCw className="w-3 h-3 animate-spin" />
            <span className="hidden sm:inline">Processing:</span>
            <span>{progressPercent}%</span>
          </div>
        )}

        {/* Backend Connectivity Status */}
        <div className="flex items-center gap-2 px-2.5 sm:px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs">
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${
              isBackendConnected ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-rose-500'
            }`}
          />
          <span className="hidden sm:inline text-slate-300 font-medium">
            {isBackendConnected ? 'FastAPI Connected' : 'Disconnected'}
          </span>
          <button
            onClick={onRefreshHealth}
            title="Refresh connection status"
            aria-label="Refresh connection status"
            className="text-slate-500 hover:text-cyan-400 transition-colors cursor-pointer p-0.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Compute Device */}
        {health && (
          <div className="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-400">
            <Cpu className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
            <span className="font-mono">{health.compute_device}</span>
          </div>
        )}

        {/* Quick Upload Button */}
        <button
          onClick={onNavigateToUpload}
          className="flex items-center gap-1.5 px-3 sm:px-3.5 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 transition-all cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
        >
          <Upload className="w-3.5 h-3.5" />
          <span className="hidden xs:inline">Upload Video</span>
        </button>
      </div>
    </header>
  );
};
