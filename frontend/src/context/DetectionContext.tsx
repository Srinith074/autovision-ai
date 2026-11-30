import React, { useState, useEffect, useRef, useCallback } from 'react';
import { api, ApiError } from '../services/api';
import { DetectionResult, ProcessingState } from '../types';
import { DetectionContext, StoredSession } from './detectionTypes';

const SESSION_STORAGE_KEY = 'autovision_private_session';

function readStoredSession(): StoredSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.sessionId && parsed?.sessionToken) {
      return parsed;
    }
  } catch {
    // Ignore invalid JSON in sessionStorage
  }
  return null;
}

export const DetectionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activeSession, setActiveSession] = useState<StoredSession | null>(() => readStoredSession());
  const [activeStatus, setActiveStatus] = useState<DetectionResult | null>(null);
  const [latestResult, setLatestResult] = useState<DetectionResult | null>(null);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [processingState, setProcessingState] = useState<ProcessingState>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // File and input selection
  const [selectedFile, setSelectedFileState] = useState<File | null>(null);
  const [originalVideoUrl, setOriginalVideoUrl] = useState<string | null>(null);
  const [uploadedMedia, setUploadedMedia] = useState<{ uploadId: string; uploadToken: string } | null>(null);
  const [uploadLoading, setUploadLoading] = useState<boolean>(false);
  const [useSample, setUseSample] = useState<boolean>(true);
  const [confThreshold, setConfThreshold] = useState<number>(0.30);
  const [sampleInfo, setSampleInfo] = useState<{ filename: string; size_mb: number; description?: string } | null>(null);

  const pollingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const pollSessionStatusRef = useRef<((id: string, token: string) => Promise<void>) | null>(null);

  // Clean helper to revoke object URLs
  const setSelectedFile = useCallback((file: File | null) => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    setSelectedFileState(file);
    if (file) {
      const url = URL.createObjectURL(file);
      objectUrlRef.current = url;
      setOriginalVideoUrl(url);
    } else {
      setOriginalVideoUrl(null);
    }
  }, []);

  // Cleanup object URL on unmount
  useEffect(() => {
    return () => {
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
    };
  }, []);

  // Load sample video metadata on mount
  useEffect(() => {
    api.getSampleVideo()
      .then(info => setSampleInfo(info))
      .catch(() => setSampleInfo(null));
  }, []);

  // Clear session helper
  const clearSession = useCallback(() => {
    if (pollingTimerRef.current) {
      clearTimeout(pollingTimerRef.current);
      pollingTimerRef.current = null;
    }
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    sessionStorage.removeItem(SESSION_STORAGE_KEY);
    setActiveSession(null);
    setActiveStatus(null);
    setIsProcessing(false);
    setProcessingState('idle');
    setErrorMessage(null);
  }, []);

  // Sequential setTimeout polling loop
  const pollSessionStatus = useCallback(async (sessionId: string, sessionToken: string) => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const res = await api.getStatus(sessionId, sessionToken, controller.signal);
      setActiveStatus(res);

      if (res.status === 'completed') {
        setIsProcessing(false);
        setProcessingState('completed');
        try {
          const finalResult = await api.getResults(sessionId, sessionToken, controller.signal);
          setLatestResult(finalResult);
          setActiveStatus(finalResult);
        } catch {
          setLatestResult(res);
        }
        return;
      }

      if (res.status === 'failed') {
        setIsProcessing(false);
        setProcessingState('failed');
        setErrorMessage(res.error || 'Video detection pipeline encountered an unrecoverable failure.');
        return;
      }

      // Determine fine-grained processing state
      if (res.status === 'queued') {
        setProcessingState('queued');
      } else if (res.processed_frames > 0 && res.processed_frames < res.total_frames) {
        setProcessingState('processing');
      } else if (res.processed_frames === res.total_frames && res.total_frames > 0) {
        setProcessingState('encoding');
      } else {
        setProcessingState('processing');
      }

      // Schedule next poll ONLY after current one succeeds (non-overlapping)
      pollingTimerRef.current = setTimeout(() => {
        pollSessionStatusRef.current?.(sessionId, sessionToken);
      }, 750);
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        if (err.status === 401 || err.status === 403 || err.status === 404) {
          clearSession();
          setErrorMessage('Session expired or not found. Please submit a new detection.');
          return;
        }
      }
      // For transient network hiccups, retry after a slightly longer backoff
      pollingTimerRef.current = setTimeout(() => {
        pollSessionStatusRef.current?.(sessionId, sessionToken);
      }, 1500);
    }
  }, [clearSession]);

  // Keep ref synchronized
  useEffect(() => {
    pollSessionStatusRef.current = pollSessionStatus;
  }, [pollSessionStatus]);

  // Restore session from sessionStorage on initial load
  useEffect(() => {
    const stored = readStoredSession();
    if (stored) {
      api.getStatus(stored.sessionId, stored.sessionToken)
        .then((status) => {
          setActiveStatus(status);
          if (status.status === 'completed') {
            setLatestResult(status);
            setProcessingState('completed');
          } else if (status.status === 'processing' || status.status === 'queued') {
            setIsProcessing(true);
            setProcessingState('processing');
            pollSessionStatus(stored.sessionId, stored.sessionToken);
          }
        })
        .catch(() => {
          clearSession();
        });
    }
  }, [pollSessionStatus, clearSession]);

  // File upload handler
  const handleFileUpload = useCallback(async (file: File) => {
    const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
    const allowed = ['.mp4', '.avi', '.mov', '.mkv'];
    if (!allowed.includes(ext)) {
      setErrorMessage(`Unsupported format '${ext}'. Allowed: MP4, AVI, MOV, MKV.`);
      return;
    }

    if (file.size <= 0) {
      setErrorMessage('The selected file is empty (0 bytes).');
      return;
    }
    const maxMb = 250;
    if (file.size > maxMb * 1024 * 1024) {
      setErrorMessage(`File exceeds the maximum upload limit of ${maxMb} MB.`);
      return;
    }

    setSelectedFile(file);
    setUseSample(false);
    setUploadedMedia(null);
    setUploadLoading(true);
    setErrorMessage(null);
    setProcessingState('uploading');

    try {
      const res = await api.uploadVideo(file);
      setUploadedMedia({ uploadId: res.upload_id, uploadToken: res.upload_token });
      setProcessingState('idle');
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Video upload failed';
      setErrorMessage(msg);
      setProcessingState('failed');
    } finally {
      setUploadLoading(false);
    }
  }, [setSelectedFile]);

  // Start detection workflow
  const startDetection = useCallback(async (onSuccessNavigate?: () => void) => {
    if (isProcessing) return;
    setErrorMessage(null);
    setIsProcessing(true);
    setProcessingState('validating');

    try {
      const payload: {
        upload_id?: string;
        upload_token?: string;
        use_sample?: boolean;
        conf_threshold: number;
      } = {
        conf_threshold: confThreshold,
      };

      if (useSample) {
        payload.use_sample = true;
      } else {
        if (!uploadedMedia?.uploadId || !uploadedMedia?.uploadToken) {
          throw new Error('Please select and upload a valid traffic video first.');
        }
        payload.upload_id = uploadedMedia.uploadId;
        payload.upload_token = uploadedMedia.uploadToken;
      }

      const res = await api.startDetection(payload);
      if (!res.session_id || !res.session_token) {
        throw new Error('Server initialized detection but failed to issue session credentials.');
      }

      const creds: StoredSession = { sessionId: res.session_id, sessionToken: res.session_token };
      sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(creds));
      setActiveSession(creds);
      setProcessingState('processing');

      if (onSuccessNavigate) {
        onSuccessNavigate();
      }

      pollSessionStatus(creds.sessionId, creds.sessionToken);
    } catch (err: unknown) {
      setIsProcessing(false);
      setProcessingState('failed');
      const msg = err instanceof Error ? err.message : 'Failed to start detection session';
      setErrorMessage(msg);
    }
  }, [isProcessing, confThreshold, useSample, uploadedMedia, pollSessionStatus]);

  return (
    <DetectionContext.Provider
      value={{
        activeSession,
        activeStatus,
        latestResult,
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
      }}
    >
      {children}
    </DetectionContext.Provider>
  );
};
