import React, { useState, useRef } from 'react';
import {
  Upload,
  FileVideo,
  Play,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Sliders,
  ArrowRight,
  Eye,
  Download,
  FileSpreadsheet,
  RotateCcw
} from 'lucide-react';
import { api } from '../services/api';
import { useDetection } from '../context/useDetection';

interface DetectionPageProps {
  onNavigateToResults: () => void;
}

export const DetectionPage: React.FC<DetectionPageProps> = ({ onNavigateToResults }) => {
  const {
    activeSession,
    activeStatus,
    isProcessing,
    processingState,
    errorMessage,
    selectedFile,
    originalVideoUrl,
    uploadedMedia,
    uploadLoading,
    useSample,
    confThreshold,
    sampleInfo,

    setSelectedFile,
    setUseSample,
    setConfThreshold,
    setErrorMessage,
    handleFileUpload,
    startDetection,
    clearSession,
  } = useDetection();

  const [isDragOver, setIsDragOver] = useState<boolean>(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const onFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      handleFileUpload(file);
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const onDropHandler = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      handleFileUpload(file);
    }
  };

  const onDragOverHandler = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(true);
  };

  const onDragLeaveHandler = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
  };

  const isStartDisabled =
    isProcessing ||
    uploadLoading ||
    (!useSample && !uploadedMedia);

  const classCounts = activeStatus?.class_counts || {
    Car: 0,
    Truck: 0,
    Bus: 0,
    Motorcycle: 0,
    Bicycle: 0,
  };

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight m-0 flex items-center gap-2">
            <FileVideo className="w-5 h-5 text-blue-400" />
            <span>Vehicle Detection & Video Processing</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Execute frame-by-frame autonomous YOLOv8 detection and isolated ByteTrack multi-object tracking.
          </p>
        </div>

        {activeSession && (
          <button
            onClick={clearSession}
            disabled={isProcessing}
            className="self-start sm:self-auto flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-slate-300 text-xs font-semibold cursor-pointer border border-slate-700 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Session</span>
          </button>
        )}
      </div>

      {/* Error Alert */}
      {errorMessage && (
        <div className="p-3.5 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-300 text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
          <button
            onClick={() => setErrorMessage(null)}
            className="text-rose-400 hover:text-rose-200 text-xs font-bold cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Upload and Configuration Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Step 1: Video Selection */}
        <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-4">
          <h3 className="text-xs font-bold text-white uppercase tracking-wider m-0">
            1. Select Input Video
          </h3>

          {/* Benchmark Video Option */}
          <div
            onClick={() => {
              if (isProcessing) return;
              setUseSample(true);
              setSelectedFile(null);
              setErrorMessage(null);
            }}
            className={`p-4 rounded-xl border text-xs cursor-pointer transition-all ${
              useSample
                ? 'bg-cyan-500/10 border-cyan-500/50 text-cyan-200 ring-1 ring-cyan-500/30'
                : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between font-semibold mb-1">
              <span>Benchmark Highway Video</span>
              {useSample && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300 font-mono font-bold">
                  ACTIVE
                </span>
              )}
            </div>
            <div className="text-[11px] text-slate-400">
              input_video.mp4 {sampleInfo ? `(${sampleInfo.size_mb} MB)` : '(Sample Video)'}
            </div>
            <div className="text-[10px] text-slate-500 mt-1">
              Standardized highway traffic sequence with cars, multi-lane flow, and perspective horizon.
            </div>
          </div>

          {/* Upload Box / Drag & Drop */}
          <div
            onDragOver={onDragOverHandler}
            onDragLeave={onDragLeaveHandler}
            onDrop={onDropHandler}
            onClick={() => !uploadLoading && !isProcessing && fileInputRef.current?.click()}
            className={`p-6 rounded-xl border-2 border-dashed text-center text-xs cursor-pointer transition-all ${
              isDragOver
                ? 'bg-cyan-500/15 border-cyan-400 text-cyan-200 scale-[1.01]'
                : !useSample && uploadedMedia
                ? 'bg-emerald-500/10 border-emerald-500/50 text-emerald-200'
                : !useSample && selectedFile
                ? 'bg-blue-500/10 border-blue-500/50 text-blue-200'
                : 'bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.avi,.mov,.mkv"
              onChange={onFileInputChange}
              disabled={isProcessing || uploadLoading}
              className="hidden"
            />
            <Upload className="w-8 h-8 mx-auto mb-2 text-slate-500" />

            {uploadLoading ? (
              <div className="text-cyan-400 font-semibold flex items-center justify-center gap-2">
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span>Uploading Video to Server...</span>
              </div>
            ) : !useSample && uploadedMedia && selectedFile ? (
              <div className="space-y-1">
                <div className="flex items-center justify-center gap-1.5 text-emerald-400 font-semibold">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Upload Ready for Detection</span>
                </div>
                <div className="text-slate-200 font-mono text-[11px] truncate max-w-xs mx-auto">
                  {selectedFile.name}
                </div>
                <div className="text-[10px] text-slate-400">
                  {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB • Upload verified
                </div>
              </div>
            ) : !useSample && selectedFile ? (
              <div>
                <div className="font-semibold text-slate-200">{selectedFile.name}</div>
                <div className="text-[10px] text-slate-400 mt-0.5">
                  {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB
                </div>
              </div>
            ) : (
              <div>
                <div className="font-semibold text-slate-300">Drag & Drop or Click to Upload</div>
                <div className="text-[10px] text-slate-500 mt-0.5">
                  Supports MP4, AVI, MOV, MKV (Max 250MB)
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Step 2: Settings & Execution */}
        <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-5">
          <h3 className="text-xs font-bold text-white uppercase tracking-wider m-0 flex items-center gap-2">
            <Sliders className="w-3.5 h-3.5 text-cyan-400" />
            <span>2. Detection Settings & Execution</span>
          </h3>

          {/* Confidence Slider */}
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between text-slate-300">
              <span>Confidence Threshold:</span>
              <span className="font-mono text-cyan-400 font-bold">{Math.round(confThreshold * 100)}%</span>
            </div>
            <input
              type="range"
              min="0.10"
              max="0.90"
              step="0.05"
              value={confThreshold}
              onChange={(e) => setConfThreshold(parseFloat(e.target.value))}
              disabled={isProcessing}
              className="w-full accent-cyan-400 cursor-pointer"
            />
            <div className="text-[10px] text-slate-500">
              Bounding box detections with softmax confidence below this threshold are rejected.
            </div>
          </div>

          {/* Model & Architecture Info */}
          <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs space-y-1.5">
            <div className="flex items-center justify-between text-slate-300 font-semibold">
              <span>Model Architecture: YOLOv8n</span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                ByteTrack MOT
              </span>
            </div>
            <div className="text-[10px] text-slate-400">
              Supported Classes: <span className="text-cyan-300">Car, Truck, Bus, Motorcycle, Bicycle</span>
            </div>
          </div>

          {/* Start Detection Action */}
          <div className="pt-2">
            <button
              onClick={() => startDetection()}
              disabled={isStartDisabled}
              className={`w-full flex items-center justify-center gap-2 py-3 rounded-xl font-bold text-xs shadow-lg transition-all ${
                isStartDisabled
                  ? 'bg-slate-800 text-slate-500 cursor-not-allowed border border-slate-700'
                  : 'bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 cursor-pointer shadow-cyan-500/25'
              }`}
            >
              {isProcessing ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin text-cyan-400" />
                  <span>
                    {processingState === 'encoding'
                      ? 'Finalizing H.264 Faststart Video...'
                      : 'Processing Frames with YOLOv8 & ByteTrack...'}
                  </span>
                </>
              ) : uploadLoading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin text-cyan-400" />
                  <span>Uploading Video...</span>
                </>
              ) : !useSample && !uploadedMedia ? (
                <>
                  <Upload className="w-4 h-4" />
                  <span>Upload Video to Start Detection</span>
                </>
              ) : (
                <>
                  <Play className="w-4 h-4 fill-current" />
                  <span>Run Detection & Tracking</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Progress & Live Processing Telemetry */}
      {(isProcessing || activeStatus) && (
        <div className="p-6 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-xl space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-3">
            <div>
              <div className="text-xs text-slate-400 font-mono">
                Session: <span className="text-cyan-300 font-semibold">{activeStatus?.session_id || activeSession?.sessionId}</span>
              </div>
              <div className="text-sm font-bold text-white mt-0.5 flex items-center gap-2">
                <span>
                  {activeStatus?.status === 'completed'
                    ? 'Detection & Tracking Complete'
                    : isProcessing
                    ? processingState === 'encoding'
                      ? 'Encoding H.264 MP4 Output...'
                      : 'Processing Frames...'
                    : 'Session Ready'}
                </span>
                {isProcessing && <RefreshCw className="w-3.5 h-3.5 animate-spin text-cyan-400" />}
              </div>
            </div>

            {activeStatus?.status === 'completed' && (
              <button
                onClick={onNavigateToResults}
                className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs cursor-pointer shadow-md transition-all"
              >
                <span>View Full Results</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Progress Bar */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs font-semibold">
              <span className="text-slate-300">
                Frames: {activeStatus?.processed_frames || 0} / {activeStatus?.total_frames || '...'}
              </span>
              <span className="font-mono text-cyan-400">{activeStatus?.progress_percent || 0}%</span>
            </div>
            <div className="w-full h-3 bg-slate-950 rounded-full overflow-hidden border border-slate-800">
              <div
                className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all duration-300"
                style={{ width: `${activeStatus?.progress_percent || 0}%` }}
              />
            </div>
          </div>

          {/* Real-Time 5-Class Telemetry Counters */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Total Unique</div>
              <div className="text-xl font-bold text-cyan-400 font-mono mt-0.5">
                {activeStatus?.total_vehicles || 0}
              </div>
              <div className="text-[10px] text-slate-500">Tracked MOT IDs</div>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Cars</div>
              <div className="text-xl font-bold text-blue-400 font-mono mt-0.5">
                {classCounts.Car || 0}
              </div>
              <div className="text-[10px] text-slate-500">Passenger cars</div>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Trucks</div>
              <div className="text-xl font-bold text-amber-400 font-mono mt-0.5">
                {classCounts.Truck || 0}
              </div>
              <div className="text-[10px] text-slate-500">Heavy trucks</div>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Buses</div>
              <div className="text-xl font-bold text-emerald-400 font-mono mt-0.5">
                {classCounts.Bus || 0}
              </div>
              <div className="text-[10px] text-slate-500">Transit vehicles</div>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Motorcycles</div>
              <div className="text-xl font-bold text-purple-400 font-mono mt-0.5">
                {classCounts.Motorcycle || 0}
              </div>
              <div className="text-[10px] text-slate-500">Two-wheelers</div>
            </div>

            <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-slate-400">Bicycles</div>
              <div className="text-xl font-bold text-yellow-400 font-mono mt-0.5">
                {classCounts.Bicycle || 0}
              </div>
              <div className="text-[10px] text-slate-500">Cycles</div>
            </div>
          </div>
        </div>
      )}

      {/* Video Previews Section */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Original Video Preview */}
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold text-slate-300 uppercase tracking-wider">
            <Eye className="w-3.5 h-3.5 text-cyan-400" />
            <span>Original Video Input</span>
          </div>
          <div className="rounded-2xl overflow-hidden bg-slate-950 border border-slate-800 aspect-video flex items-center justify-center shadow-lg">
            {originalVideoUrl ? (
              <video src={originalVideoUrl} controls className="w-full h-full object-contain" />
            ) : useSample ? (
              <div className="text-center p-6 space-y-2">
                <FileVideo className="w-8 h-8 text-cyan-400 mx-auto" />
                <div className="text-xs text-slate-300 font-semibold">input_video.mp4</div>
                <div className="text-[10px] text-slate-500">Benchmark highway traffic sample</div>
              </div>
            ) : (
              <div className="text-xs text-slate-500">No original video selected</div>
            )}
          </div>
        </div>

        {/* Processed Video Preview */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold text-slate-300 uppercase tracking-wider">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              <span>Annotated Output Preview</span>
            </div>
            {activeStatus?.status === 'completed' && activeSession && (
              <div className="flex items-center gap-2">
                <a
                  href={api.getVideoDownloadUrl(activeSession.sessionId, activeSession.sessionToken)}
                  download
                  className="flex items-center gap-1 text-[11px] text-cyan-400 hover:text-cyan-300 transition-colors"
                >
                  <Download className="w-3 h-3" />
                  <span>Download Video</span>
                </a>
                <span className="text-slate-600">•</span>
                <a
                  href={api.getCsvDownloadUrl(activeSession.sessionId, activeSession.sessionToken)}
                  download
                  className="flex items-center gap-1 text-[11px] text-purple-400 hover:text-purple-300 transition-colors"
                >
                  <FileSpreadsheet className="w-3 h-3" />
                  <span>Download CSV</span>
                </a>
              </div>
            )}
          </div>
          <div className="rounded-2xl overflow-hidden bg-slate-950 border border-slate-800 aspect-video flex items-center justify-center shadow-lg">
            {activeStatus?.status === 'completed' && activeSession ? (
              <video
                ref={(el) => { if (el) el.setAttribute('referrerpolicy', 'no-referrer'); }}
                src={api.getVideoStreamUrl(activeSession.sessionId, activeSession.sessionToken)}
                controls
                autoPlay
                muted
                playsInline
                className="w-full h-full object-contain"
              />
            ) : (
              <div className="text-xs text-slate-500 text-center p-6">
                Processed video with bounding boxes will render here after detection completes.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
