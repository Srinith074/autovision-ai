export type VehicleClass = 'Car' | 'Motorcycle' | 'Bus' | 'Truck' | 'Bicycle';

export interface HealthStatus {
  status: string;
  system: string;
  version?: string;
  timestamp?: number;
  compute_device: string;
  device?: string;
  model_loaded: boolean | string;
  max_upload_size_mb?: number;
  max_video_duration_sec?: number;
  sample_video_available: boolean;
  storage?: {
    ephemeral: boolean;
    uploads_ready: boolean;
    outputs_ready: boolean;
  };
}

export interface TrackedVehicle {
  track_id: number;
  class: string;
  confidence: number;
  first_frame: number;
  last_frame: number;
  observed_frames?: number;
  duration_frames?: number;
  first_timestamp?: number;
  last_timestamp?: number;
}

export type ProcessingState =
  | 'idle'
  | 'uploading'
  | 'validating'
  | 'queued'
  | 'processing'
  | 'encoding'
  | 'completed'
  | 'failed';

export interface DetectionResult {
  session_id: string;
  source_name: string;
  status: 'processing' | 'completed' | 'failed' | 'queued';
  progress_percent: number;
  processed_frames: number;
  total_frames: number;
  current_fps: number;
  total_vehicles: number;
  class_counts: {
    Car: number;
    Truck: number;
    Bus: number;
    Motorcycle: number;
    Bicycle: number;
  };
  mean_confidence: number;
  duration_seconds: number;
  video_url: string;
  csv_url: string;
  tracked_vehicles: TrackedVehicle[];
  device?: string;
  device_label?: string;
  encoder_backend?: string;
  error?: string | null;
  available?: boolean;
}
