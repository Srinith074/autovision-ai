import React from 'react';
import {
  BookOpen,
  Eye,
  Layers,
  ShieldCheck,
  AlertTriangle,
  FileCode2,
  Terminal,
  Activity,
} from 'lucide-react';

export const AboutPage: React.FC = () => {
  return (
    <div className="space-y-6 max-w-4xl text-xs">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white tracking-tight m-0 flex items-center gap-2">
          <BookOpen className="w-5 h-5 text-purple-400" />
          <span>About AutoVision AI</span>
        </h2>
        <p className="text-xs text-slate-400 mt-0.5">
          Academic Project Architecture • B.Tech Third-Year Deep Learning Course Project
        </p>
      </div>

      {/* Problem Statement & Project Objective */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-2.5">
          <h3 className="text-sm font-bold text-cyan-400 uppercase tracking-wider m-0">
            1. Problem Statement
          </h3>
          <p className="text-slate-300 leading-relaxed m-0 text-[11px]">
            Traditional roadway monitoring relies on inductive loop sensors and manual counting, which suffer from high physical maintenance costs, pavement wear, and an inability to distinguish multi-modal traffic (cars, trucks, buses, motorcycles, bicycles). Video-based autonomous detection provides intelligent, scalable, and non-intrusive roadway telemetry from existing camera infrastructure.
          </p>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-2.5">
          <h3 className="text-sm font-bold text-emerald-400 uppercase tracking-wider m-0">
            2. Project Objective
          </h3>
          <p className="text-slate-300 leading-relaxed m-0 text-[11px]">
            AutoVision AI modernizes legacy vehicle monitoring into an end-to-end deep learning pipeline. It ingests traffic video footage, performs high-throughput bounding box regression using Ultralytics YOLOv8, assigns persistent tracking identities using ByteTrack to track vehicles across frames, applies confidence-weighted class voting, and delivers browser-playable H.264 video with structured CSV telemetry.
          </p>
        </div>
      </div>

      {/* Modern Pipeline Methodology */}
      <div className="p-6 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-4">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider m-0 flex items-center gap-2">
          <Layers className="w-4 h-4 text-blue-400" />
          <span>3. Deep Learning Pipeline Architecture</span>
        </h3>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-1">
          <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
            <div className="text-cyan-400 font-bold text-sm flex items-center gap-1.5">
              <Terminal className="w-4 h-4" />
              <span>YOLOv8 Detection</span>
            </div>
            <p className="text-slate-400 leading-relaxed m-0 text-[11px]">
              Single-stage anchor-free convolutional network predicting bounding box coordinates and class probability distributions in a single forward pass. Optimized for real-time inference on Apple Silicon MPS and Linux CPU.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
            <div className="text-purple-400 font-bold text-sm flex items-center gap-1.5">
              <Activity className="w-4 h-4" />
              <span>ByteTrack MOT</span>
            </div>
            <p className="text-slate-400 leading-relaxed m-0 text-[11px]">
              Session-isolated Multi-Object Tracking using Kalman filter state propagation and two-stage Hungarian association. Matches both high-confidence and low-confidence detections to maintain track continuity through occlusions.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
            <div className="text-emerald-400 font-bold text-sm flex items-center gap-1.5">
              <FileCode2 className="w-4 h-4" />
              <span>H.264 Faststart Output</span>
            </div>
            <p className="text-slate-400 leading-relaxed m-0 text-[11px]">
              Raw video frames are encoded via FFmpeg (<code className="text-slate-200">libx264</code>, <code className="text-slate-200">yuv420p</code>) with <code className="text-slate-200">+faststart</code> metadata, enabling immediate native video playback and seeking in modern web browsers.
            </p>
          </div>
        </div>
      </div>

      {/* Supported Vehicle Classifications */}
      <div className="p-6 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-3">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider m-0 flex items-center gap-2">
          <Eye className="w-4 h-4 text-cyan-400" />
          <span>4. Supported Vehicle Classifications (COCO Target Classes)</span>
        </h3>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-1">
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
            <div className="font-bold text-blue-400">Car</div>
            <div className="text-[10px] text-slate-500 font-mono">COCO #2</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
            <div className="font-bold text-amber-400">Truck</div>
            <div className="text-[10px] text-slate-500 font-mono">COCO #7</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
            <div className="font-bold text-emerald-400">Bus</div>
            <div className="text-[10px] text-slate-500 font-mono">COCO #5</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
            <div className="font-bold text-purple-400">Motorcycle</div>
            <div className="text-[10px] text-slate-500 font-mono">COCO #3</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-center space-y-1">
            <div className="font-bold text-yellow-400">Bicycle</div>
            <div className="text-[10px] text-slate-500 font-mono">COCO #1</div>
          </div>
        </div>
      </div>

      {/* Academic Methodology & Known Limitations */}
      <div className="p-6 rounded-2xl bg-slate-900/80 border border-amber-500/30 bg-amber-950/10 shadow-md space-y-3">
        <h3 className="text-sm font-bold text-amber-400 uppercase tracking-wider m-0 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-400" />
          <span>5. Academic Transparency & Known Limitations</span>
        </h3>

        <div className="space-y-2 text-slate-300 text-[11px] leading-relaxed">
          <p className="m-0">
            <strong>Unique Trajectories vs. Physical Traffic Flux:</strong> AutoVision AI measures <em>Unique Tracked Vehicles</em> (the count of distinct, persistent Kalman trajectories maintained by ByteTrack with $\ge 3$ consecutive frames). It does not currently compute virtual tripwire line-crossing flux.
          </p>
          <p className="m-0">
            <strong>Tracking Fragmentation:</strong> In open-perspective highway recordings, distant vehicles near the camera horizon frequently drop below the 0.30 detection confidence threshold due to heat haze and low pixel density, occasionally re-initializing as new tracks when entering foreground view. On the 120-frame benchmark ground truth, this produced a documented 40% counting overestimation (14 predicted tracks vs 10 physical vehicles), despite achieving 100% vehicle recall and 100% classification accuracy.
          </p>
          <p className="m-0">
            <strong>Confidence vs. Accuracy:</strong> Softmax prediction probabilities (e.g. 55.1% mean confidence) reflect neural network bounding-box certainty, distinct from empirical counting and classification accuracy against manual human labels.
          </p>
        </div>
      </div>

      {/* Academic Citation & Foundation Attribution */}
      <div className="p-6 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-md space-y-3">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider m-0 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-cyan-400" />
          <span>6. Foundation Pedigree & MIT Attribution</span>
        </h3>

        <div className="p-4 rounded-xl bg-slate-950/80 border border-slate-800/80 space-y-2 text-slate-300">
          <div className="font-semibold text-slate-200">
            Foundation Repository: <em>vehicle_counting_tensorflow</em> (2018)
          </div>
          <p className="text-slate-400 leading-relaxed m-0 text-[11px]">
            Original project by <strong>Ahmet Özlü</strong> provided early prototypes for TensorFlow 1.x SSD-MobileNet video detection and traffic measurement. In this academic portfolio project, the system was thoroughly modernized to PyTorch 2.15, Ultralytics YOLOv8, ByteTrack ID tracking, FastAPI backend APIs with private session tokens, and a responsive React 19 + Tailwind CSS user interface under the terms of the MIT License.
          </p>
        </div>
      </div>
    </div>
  );
};
