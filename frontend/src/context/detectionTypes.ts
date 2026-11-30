import { createContext } from 'react';
import { DetectionResult, ProcessingState } from '../types';

export interface StoredSession {
  sessionId: string;
  sessionToken: string;
}

export interface DetectionContextType {
  activeSession: StoredSession | null;
  activeStatus: DetectionResult | null;
  latestResult: DetectionResult | null;
  isProcessing: boolean;
  processingState: ProcessingState;
  errorMessage: string | null;
  selectedFile: File | null;
  originalVideoUrl: string | null;
  uploadedMedia: { uploadId: string; uploadToken: string } | null;
  uploadLoading: boolean;
  useSample: boolean;
  confThreshold: number;
  sampleInfo: { filename: string; size_mb: number; description?: string } | null;

  setSelectedFile: (file: File | null) => void;
  setUseSample: (val: boolean) => void;
  setConfThreshold: (val: number) => void;
  setErrorMessage: (msg: string | null) => void;
  handleFileUpload: (file: File) => Promise<void>;
  startDetection: (onSuccessNavigate?: () => void) => Promise<void>;
  clearSession: () => void;
}

export const DetectionContext = createContext<DetectionContextType | undefined>(undefined);
