import { HealthStatus, DetectionResult } from '../types';

/**
 * AutoVision AI - Production API Client
 *
 * Defaults to relative '/api' endpoints when VITE_API_URL is unset, which
 * routes through Vite's local development proxy (port 8000) or through a
 * production reverse proxy (e.g. Vercel rewrite or Nginx).
 * If VITE_API_URL is explicitly set, requests target that host.
 */
const envApiUrl = (import.meta.env.VITE_API_URL || '').trim().replace(/\/$/, '');

// Normalize host URL (strip trailing /api if user specified it in VITE_API_URL)
export const API_HOST_URL = envApiUrl.endsWith('/api')
  ? envApiUrl.slice(0, -4)
  : envApiUrl;

export const API_BASE_URL = API_HOST_URL ? `${API_HOST_URL}/api` : '/api';

/**
 * Resolves a relative API or media path against API_HOST_URL.
 */
export const resolveApiUrl = (path: string): string => {
  if (!path) return '';
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_HOST_URL}${cleanPath}`;
};

export interface UploadResponse {
  success: boolean;
  upload_id: string;
  upload_token: string;
  original_name: string;
  size_mb: number;
  duration_seconds: number;
  resolution: string;
}

export class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

/**
 * Safe fetch wrapper with configurable request timeout and standardized error extraction.
 */
async function fetchWithTimeout(
  input: RequestInfo | URL,
  init?: RequestInit,
  timeoutMs = 15000
): Promise<Response> {
  const controller = new AbortController();
  const callerSignal = init?.signal;

  // Combine caller's signal with our timeout signal
  const timeoutId = setTimeout(() => {
    controller.abort(new Error(`Request timed out after ${timeoutMs}ms`));
  }, timeoutMs);

  const abortHandler = () => controller.abort(callerSignal?.reason);
  if (callerSignal) {
    if (callerSignal.aborted) {
      clearTimeout(timeoutId);
      throw callerSignal.reason;
    }
    callerSignal.addEventListener('abort', abortHandler, { once: true });
  }

  try {
    const res = await fetch(input, {
      ...init,
      signal: controller.signal,
    });
    return res;
  } catch (err: unknown) {
    if (err instanceof Error) {
      if (err.name === 'AbortError' && callerSignal?.aborted) {
        throw new ApiError('Request was canceled.', 0);
      }
      if (err.message.includes('timed out')) {
        throw new ApiError(err.message, 408);
      }
      if (err.message.includes('Failed to fetch') || err.message.includes('NetworkError')) {
        throw new ApiError('Unable to connect to AutoVision backend. Is the server running?', 503);
      }
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
    if (callerSignal) {
      callerSignal.removeEventListener('abort', abortHandler);
    }
  }
}

async function extractErrorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const json = await res.json();
    if (json?.detail) {
      if (typeof json.detail === 'string') return json.detail;
      if (Array.isArray(json.detail) && json.detail[0]?.msg) {
        return json.detail[0].msg;
      }
    }
  } catch {
    // Non-JSON error body
  }

  if (res.status === 429) {
    return 'Rate limit exceeded. Please wait a moment before trying again.';
  }
  if (res.status === 401 || res.status === 403) {
    return 'Session expired or unauthorized. Please re-run detection.';
  }
  if (res.status === 404) {
    return 'Session or resource not found (it may have expired).';
  }
  if (res.status === 503) {
    return 'The backend service is currently unavailable.';
  }
  return `${fallback} (HTTP ${res.status})`;
}

export const api = {
  hostUrl: API_HOST_URL,
  baseUrl: API_BASE_URL,
  resolveUrl: resolveApiUrl,

  getVideoStreamUrl(sessionId: string, token: string): string {
    return resolveApiUrl(
      `/api/stream/video/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(token)}`
    );
  },

  getVideoDownloadUrl(sessionId: string, token: string): string {
    return resolveApiUrl(
      `/api/download/video/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(token)}`
    );
  },

  getCsvDownloadUrl(sessionId: string, token: string): string {
    return resolveApiUrl(
      `/api/download/csv/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(token)}`
    );
  },

  async getHealth(signal?: AbortSignal): Promise<HealthStatus> {
    const res = await fetchWithTimeout(`${API_BASE_URL}/health`, { signal }, 8000);
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Backend health check failed');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  async getSampleVideo(signal?: AbortSignal): Promise<{ filename: string; size_mb: number; description: string }> {
    const res = await fetchWithTimeout(`${API_BASE_URL}/sample-video`, { signal }, 8000);
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Benchmark video metadata unavailable');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  async uploadVideo(file: File, signal?: AbortSignal): Promise<UploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/upload`,
      {
        method: 'POST',
        body: formData,
        signal,
      },
      60000 // 60s timeout for large uploads
    );
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Video upload failed');
      throw new ApiError(detail, res.status);
    }
    const data: UploadResponse = await res.json();
    if (!data.upload_id || !data.upload_token) {
      throw new ApiError('Upload succeeded but server did not return valid credentials.', 500);
    }
    return data;
  },

  async startDetection(
    params: {
      upload_id?: string;
      upload_token?: string;
      use_sample?: boolean;
      conf_threshold?: number;
    },
    signal?: AbortSignal
  ): Promise<{
    success: boolean;
    session_id: string;
    session_token: string;
    status: string;
    message: string;
  }> {
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/detect`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
        signal,
      },
      15000
    );
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Failed to initialize detection pipeline');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  async getStatus(sessionId: string, token: string, signal?: AbortSignal): Promise<DetectionResult> {
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/status/${encodeURIComponent(sessionId)}`,
      {
        headers: { 'X-Session-Token': token },
        signal,
      },
      10000
    );
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Status check failed');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  async getResults(sessionId: string, token: string, signal?: AbortSignal): Promise<DetectionResult> {
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/results/${encodeURIComponent(sessionId)}`,
      {
        headers: { 'X-Session-Token': token },
        signal,
      },
      15000
    );
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Results retrieval failed');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  async getLatestResult(sessionId: string, token: string, signal?: AbortSignal): Promise<DetectionResult> {
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/latest-result?session_id=${encodeURIComponent(sessionId)}`,
      {
        headers: { 'X-Session-Token': token },
        signal,
      },
      10000
    );
    if (!res.ok) {
      const detail = await extractErrorDetail(res, 'Failed to fetch latest session result');
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },
};
