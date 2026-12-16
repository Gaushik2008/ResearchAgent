import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

class ApiClient {
  private client: AxiosInstance;
  private accessToken: string | null = null;
  private refreshToken: string | null = null;

  constructor() {
    this.client = axios.create({
      baseURL: `${API_URL}/api/v1`,
      headers: {
        'Content-Type': 'application/json',
      },
      withCredentials: true,
    });

    this.client.interceptors.request.use(
      (config: InternalAxiosRequestConfig) => {
        if (this.accessToken && config.headers) {
          config.headers.Authorization = `Bearer ${this.accessToken}`;
        }
        return config;
      },
      (error) => Promise.reject(error)
    );

    this.client.interceptors.response.use(
      (response) => response,
      async (error: AxiosError) => {
        const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

        if (error.response?.status === 401 && !originalRequest._retry && this.refreshToken) {
          originalRequest._retry = true;
          try {
            await this.refreshAccessToken();
            if (originalRequest.headers) {
              originalRequest.headers.Authorization = `Bearer ${this.accessToken}`;
            }
            return this.client(originalRequest);
          } catch {
            this.clearTokens();
            if (typeof window !== 'undefined') {
              window.location.href = '/login';
            }
          }
        }
        return Promise.reject(error);
      }
    );

    // Load tokens from localStorage on init
    if (typeof window !== 'undefined') {
      this.accessToken = localStorage.getItem('access_token');
      this.refreshToken = localStorage.getItem('refresh_token');
    }
  }

  setTokens(accessToken: string, refreshToken: string) {
    this.accessToken = accessToken;
    this.refreshToken = refreshToken;
    if (typeof window !== 'undefined') {
      localStorage.setItem('access_token', accessToken);
      localStorage.setItem('refresh_token', refreshToken);
    }
  }

  clearTokens() {
    this.accessToken = null;
    this.refreshToken = null;
    if (typeof window !== 'undefined') {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
    }
  }

  async refreshAccessToken(): Promise<void> {
    if (!this.refreshToken) throw new Error('No refresh token');
    const response = await axios.post(`${API_URL}/api/v1/refresh`, {}, {
      headers: { Authorization: `Bearer ${this.refreshToken}` },
    });
    this.setTokens(response.data.access_token, response.data.refresh_token);
  }

  // Auth
  async register(email: string, password: string, fullName?: string) {
    const response = await this.client.post('/register', { email, password, full_name: fullName });
    this.setTokens(response.data.access_token, response.data.refresh_token);
    return response.data;
  }

  async login(email: string, password: string) {
    const response = await this.client.post('/login', { email, password });
    this.setTokens(response.data.access_token, response.data.refresh_token);
    return response.data;
  }

  async logout() {
    this.clearTokens();
  }

  async getMe() {
    const response = await this.client.get('/me');
    return response.data;
  }

  // Research
  async createResearch(question: string, mode: 'quick' | 'standard' | 'deep', config?: Record<string, unknown>) {
    const response = await this.client.post('/research', { question, mode, config });
    return response.data;
  }

  async listResearch(params?: { skip?: number; limit?: number; status?: string }) {
    const response = await this.client.get('/research', { params });
    return response.data;
  }

  async getResearch(runId: string) {
    const response = await this.client.get(`/research/${runId}`);
    return response.data;
  }

  async deleteResearch(runId: string) {
    const response = await this.client.delete(`/research/${runId}`);
    return response.data;
  }

  // Innovation Features (Sections 15-19)
  async getEvidenceGraph(runId: string) {
    const response = await this.client.get(`/research/${runId}/evidence-graph`);
    return response.data;
  }

  async getCoverageMap(runId: string) {
    const response = await this.client.get(`/research/${runId}/coverage-map`);
    return response.data;
  }

  async getContradictions(runId: string) {
    const response = await this.client.get(`/research/${runId}/contradictions`);
    return response.data;
  }

  async getReproducibilityManifest(runId: string) {
    const response = await this.client.get(`/research/${runId}/reproducibility-manifest`);
    return response.data;
  }

  // SSE stream
  createEventSource(runId: string): EventSource {
    const token = this.accessToken;
    const url = `${API_URL}/api/v1/research/${runId}/stream?token=${encodeURIComponent(token || '')}`;
    return new EventSource(url);
  }

  // Models
  async getModels() {
    const response = await this.client.get('/models');
    return response.data;
  }
}

export const api = new ApiClient();
export default api;