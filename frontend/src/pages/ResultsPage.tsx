import React, { useState } from 'react';
import {
  FileCheck2,
  Download,
  FileSpreadsheet,
  RotateCcw,
  AlertCircle,
  Cpu,
  Clock,
  Gauge,
  Film,
  Info,
  RefreshCw,
} from 'lucide-react';
import { DetectionResult } from '../types';
import { api } from '../services/api';

interface ResultsPageProps {
  result: DetectionResult | null;
  sessionToken: string | null;
  onNavigateToDetection: () => void;
}

export const ResultsPage: React.FC<ResultsPageProps> = ({
  result,
  sessionToken,
  onNavigateToDetection,
}) => {
  const [videoError, setVideoError] = useState<boolean>(false);
  const [videoKey, setVideoKey] = useState<number>(0);

  if (!result || result.status !== 'completed') {
    return (
      <div className="p-12 text-center space-y-4 rounded-2xl bg-slate-900/80 border border-slate-800 max-w-xl mx-auto my-12 shadow-xl">
        <AlertCircle className="w-12 h-12 text-slate-600 mx-auto" />
        <h3 className="text-base font-bold text-white m-0">No Completed Detection Results</h3>
        <p className="text-xs text-slate-400 max-w-sm mx-auto leading-relaxed">
          Please run a vehicle detection analysis on a traffic video first to view annotated playback and structured CSV telemetry.
        </p>
        <div className="pt-2">
          <button
            onClick={onNavigateToDetection}
            className="px-5 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs cursor-pointer shadow-lg shadow-cyan-500/20 transition-all"
          >
            Go to Vehicle Detection
          </button>
        </div>
      </div>
    );
  }

  const classCounts = result.class_counts || {
    Car: 0,
    Truck: 0,
    Bus: 0,
    Motorcycle: 0,
    Bicycle: 0,
  };

  const videoStreamUrl = sessionToken
    ? api.getVideoStreamUrl(result.session_id, sessionToken)
    : '';

  const classBadgeColor = (cls: string) => {
    switch (cls.toLowerCase()) {
      case 'car':
        return 'bg-blue-500/15 text-blue-300 border-blue-500/30';
      case 'truck':
        return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
      case 'bus':
        return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
      case 'motorcycle':
        return 'bg-purple-500/15 text-purple-300 border-purple-500/30';
      case 'bicycle':
        return 'bg-yellow-500/15 text-yellow-300 border-yellow-500/30';
      default:
        return 'bg-slate-700 text-slate-300 border-slate-600';
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Header and Download Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight m-0 flex items-center gap-2">
            <FileCheck2 className="w-5 h-5 text-emerald-400" />
            <span>Detection Results & Telemetry</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Session: <span className="font-mono text-cyan-300 font-semibold">{result.session_id}</span> • Source:{' '}
            <span className="text-slate-300">{result.source_name}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Download Video */}
          <a
            href={sessionToken ? api.getVideoDownloadUrl(result.session_id, sessionToken) : '#'}
            download
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 transition-all cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download Video</span>
          </a>

          {/* Download CSV */}
          <a
            href={sessionToken ? api.getCsvDownloadUrl(result.session_id, sessionToken) : '#'}
            download
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 font-semibold text-xs transition-all cursor-pointer"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-purple-400" />
            <span>Download CSV</span>
          </a>
        </div>
      </div>

      {/* Video Player Card */}
      <div className="rounded-2xl overflow-hidden bg-slate-950 border border-slate-800 aspect-video shadow-2xl relative flex items-center justify-center">
        {videoError ? (
          <div className="p-8 text-center space-y-3 max-w-md">
            <AlertCircle className="w-10 h-10 text-amber-400 mx-auto" />
            <div className="text-sm font-bold text-white">Video Stream Unavailable</div>
            <p className="text-xs text-slate-400 leading-relaxed">
              The in-browser stream could not be loaded or the session token may have expired. You can retry loading the stream or download the processed MP4 directly.
            </p>
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                onClick={() => {
                  setVideoError(false);
                  setVideoKey((k) => k + 1);
                }}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold cursor-pointer border border-slate-700"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Retry Playback</span>
              </button>
              {sessionToken && (
                <a
                  href={api.getVideoDownloadUrl(result.session_id, sessionToken)}
                  download
                  className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download MP4</span>
                </a>
              )}
            </div>
          </div>
        ) : (
          <video
            key={videoKey}
            ref={(el) => { if (el) el.setAttribute('referrerpolicy', 'no-referrer'); }}
            src={videoStreamUrl}
            controls
            autoPlay
            muted
            playsInline
            onError={() => setVideoError(true)}
            className="w-full h-full object-contain"
          />
        )}
      </div>

      {/* Performance & Hardware Pipeline Telemetry Bar */}
      <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 text-xs flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2 text-slate-300">
          <Cpu className="w-4 h-4 text-cyan-400 shrink-0" />
          <span>Device:</span>
          <span className="font-semibold text-white font-mono">
            {result.device_label || result.device || 'CPU'}
          </span>
        </div>

        <div className="flex items-center gap-2 text-slate-300">
          <Gauge className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>Throughput:</span>
          <span className="font-semibold text-white font-mono">{result.current_fps} FPS</span>
        </div>

        <div className="flex items-center gap-2 text-slate-300">
          <Clock className="w-4 h-4 text-purple-400 shrink-0" />
          <span>Processing Duration:</span>
          <span className="font-semibold text-white font-mono">{result.duration_seconds}s</span>
        </div>

        <div className="flex items-center gap-2 text-slate-300">
          <Film className="w-4 h-4 text-blue-400 shrink-0" />
          <span>Frames:</span>
          <span className="font-semibold text-white font-mono">
            {result.processed_frames} / {result.total_frames}
          </span>
        </div>
      </div>

      {/* 5-Class Breakdown KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Total Unique</div>
          <div className="text-2xl font-extrabold text-cyan-400 font-mono mt-1">
            {result.total_vehicles}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Tracked MOT IDs</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Cars</div>
          <div className="text-2xl font-bold text-blue-400 font-mono mt-1">
            {classCounts.Car || 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Passenger cars</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Trucks</div>
          <div className="text-2xl font-bold text-amber-400 font-mono mt-1">
            {classCounts.Truck || 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Heavy transport</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Buses</div>
          <div className="text-2xl font-bold text-emerald-400 font-mono mt-1">
            {classCounts.Bus || 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Transit vehicles</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Motorcycles</div>
          <div className="text-2xl font-bold text-purple-400 font-mono mt-1">
            {classCounts.Motorcycle || 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Two-wheelers</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Bicycles</div>
          <div className="text-2xl font-bold text-yellow-400 font-mono mt-1">
            {classCounts.Bicycle || 0}
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Cycles</div>
        </div>

        <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800">
          <div className="text-slate-400 text-xs">Mean Confidence</div>
          <div className="text-2xl font-bold text-white font-mono mt-1">
            {result.mean_confidence}%
          </div>
          <div className="text-[10px] text-slate-500 mt-1">Softmax probability</div>
        </div>
      </div>

      {/* Tracking vs Flux Notice */}
      <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 text-xs flex items-start gap-3 text-slate-400">
        <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
        <p className="m-0 leading-relaxed text-[11px]">
          <strong>Tracking Methodology Note:</strong> The metric above measures <em>Unique Tracked Vehicles</em> (persistent trajectories maintained across consecutive frames by ByteTrack with confidence-weighted voting). In perspective highway footage, distant vehicles near the horizon may drop below detection threshold and re-initialize as new tracks (tracking fragmentation).
        </p>
      </div>

      {/* Tracked Vehicles Table */}
      <div className="rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md overflow-hidden space-y-3 p-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h3 className="text-sm font-bold text-white uppercase tracking-wider m-0">
              Vehicle Trajectories & Telemetry Log
            </h3>
            <p className="text-[11px] text-slate-400 m-0 mt-0.5">
              Verified multi-frame observations matching CSV export schema
            </p>
          </div>
          <span className="text-xs text-slate-400 font-mono">
            {result.tracked_vehicles?.length || 0} unique trajectories
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs min-w-[700px]">
            <thead className="bg-slate-950 border-b border-slate-800 text-slate-400 uppercase font-mono text-[10px]">
              <tr>
                <th className="py-2.5 px-4">Track ID</th>
                <th className="py-2.5 px-3">Vehicle Class</th>
                <th className="py-2.5 px-3">Mean Conf</th>
                <th className="py-2.5 px-3">Observed Frames</th>
                <th className="py-2.5 px-3">Duration (Frames)</th>
                <th className="py-2.5 px-3">First Seen</th>
                <th className="py-2.5 px-4">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px] text-slate-300">
              {result.tracked_vehicles && result.tracked_vehicles.length > 0 ? (
                result.tracked_vehicles.map((v) => (
                  <tr key={v.track_id} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-2.5 px-4 font-bold text-cyan-400">#{v.track_id}</td>
                    <td className="py-2.5 px-3 font-sans">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${classBadgeColor(v.class)}`}>
                        {v.class}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">{v.confidence}%</td>
                    <td className="py-2.5 px-3 text-slate-200">{v.observed_frames ?? '-'}</td>
                    <td className="py-2.5 px-3 text-slate-400">
                      {v.duration_frames ?? (v.last_frame - v.first_frame + 1)}
                    </td>
                    <td className="py-2.5 px-3 text-slate-400">
                      F{v.first_frame} {v.first_timestamp !== undefined ? `(${v.first_timestamp.toFixed(2)}s)` : ''}
                    </td>
                    <td className="py-2.5 px-4 text-slate-400">
                      F{v.last_frame} {v.last_timestamp !== undefined ? `(${v.last_timestamp.toFixed(2)}s)` : ''}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-500 font-sans">
                    No individual tracking records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            onClick={onNavigateToDetection}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold cursor-pointer border border-slate-700 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Analyze Another Video</span>
          </button>
        </div>
      </div>
    </div>
  );
};
