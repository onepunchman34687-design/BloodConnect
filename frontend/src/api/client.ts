import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios';

/**
 * One Axios instance for the whole app.
 *
 * Credentials: the session lives in an HTTP-only cookie, so every request must
 * carry cookies (`withCredentials`). The browser sends them; JavaScript cannot
 * read them.
 *
 * CSRF: the server also needs the CSRF token in the X-CSRFToken header on every
 * write request. We fetch it once, then reuse it. If the server rejects the
 * token (for example after the session changed), we fetch a fresh one and retry
 * exactly once.
 */

const baseURL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');

export const api = axios.create({
  baseURL,
  withCredentials: true,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
});

export type ApiErrorBody = {
  error: string;
  code: string;
  fields?: Record<string, string>;
};

let csrfToken: string | null = null;

export async function getCsrfToken(force = false): Promise<string> {
  if (!force && csrfToken) return csrfToken;
  const response = await api.get<{ csrf_token: string }>('/api/auth/csrf');
  csrfToken = response.data.csrf_token;
  return csrfToken;
}

export function clearCsrfToken(): void {
  csrfToken = null;
}

const SAFE_METHODS = new Set(['get', 'head', 'options']);

api.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  const method = (config.method ?? 'get').toLowerCase();
  if (!SAFE_METHODS.has(method)) {
    config.headers.set('X-CSRFToken', await getCsrfToken());
  }
  return config;
});

type RetriableConfig = InternalAxiosRequestConfig & { _csrfRetried?: boolean };

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorBody>) => {
    const config = error.config as RetriableConfig | undefined;
    const isCsrfFailure =
      error.response?.status === 400 && error.response?.data?.code === 'csrf_failed';

    if (isCsrfFailure && config && !config._csrfRetried) {
      config._csrfRetried = true;
      await getCsrfToken(true);
      return api.request(config);
    }
    throw error;
  },
);

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data as ApiErrorBody | undefined;
    if (body?.error) return body.error;
    if (error.code === 'ERR_NETWORK') {
      return 'Cannot reach the server. Check that the backend is running.';
    }
    if (error.code === 'ECONNABORTED') {
      return 'The server took too long to answer. Please try again.';
    }
  }
  return 'Something went wrong. Please try again.';
}

export function fieldErrors(error: unknown): Record<string, string> {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data as ApiErrorBody | undefined;
    return body?.fields ?? {};
  }
  return {};
}
