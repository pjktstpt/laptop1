import axios, { AxiosInstance, AxiosRequestConfig } from 'axios';

// ─────────────────────────── TypeScript Interfaces ───────────────────────────

export interface HealthResponse {
  status: string;
  version: string;
  environment: string;
  services: {
    database: string;
    redis: string;
  };
  timestamp: string;
}

export interface TourPackage {
  id: number;
  package_code: string;
  name: string;
  category: string;
  destination: string;
  duration_days: number;
  duration_nights: number;
  status: 'active' | 'inactive' | 'withdrawn';
  source_url: string;
  description?: string;
  highlights?: string[];
  inclusions?: string[];
  exclusions?: string[];
  last_synced_at: string;
  created_at: string;
  updated_at: string;
  document_count?: number;
  prices?: PackagePrice[];
  itinerary?: ItineraryDay[];
  accommodations?: Accommodation[];
  transports?: Transport[];
  documents?: PackageDocument[];
}

export interface PackagePrice {
  id: number;
  package_id: number;
  price_type: string;
  amount: number;
  currency: string;
  valid_from?: string;
  valid_to?: string;
  is_validated: boolean;
}

export interface ItineraryDay {
  id: number;
  package_id: number;
  day_number: number;
  title: string;
  description: string;
  locations?: string[];
  meals_included?: string[];
}

export interface Accommodation {
  id: number;
  package_id: number;
  city: string;
  hotel_name: string;
  category?: string;
  nights: number;
  meal_plan?: string;
}

export interface Transport {
  id: number;
  package_id: number;
  transport_type: 'train' | 'flight' | 'bus' | 'other';
  from_location: string;
  to_location: string;
  departure_date?: string;
  train_number?: string;
  flight_number?: string;
  class?: string;
}

export interface PackageDocument {
  id: number;
  package_id: number;
  filename: string;
  original_url: string;
  file_hash?: string;
  version: number;
  download_date: string;
  extraction_status: 'pending' | 'processing' | 'success' | 'failed' | 'skipped';
  validation_status: 'pending' | 'valid' | 'invalid' | 'warning';
  extraction_record_count?: number;
}

export interface ExtractionResult {
  id: number;
  document_id: number;
  document_filename?: string;
  package_code?: string;
  page_number?: number;
  extraction_method: string;
  tables_found: number;
  status: 'success' | 'failed' | 'partial';
  confidence_score?: number;
  error_message?: string;
  processing_duration_ms?: number;
  created_at: string;
}

export interface AdminStats {
  total_packages: number;
  active_packages: number;
  inactive_packages: number;
  verified_documents: number;
  total_documents: number;
  extraction_failures: number;
  total_conversations: number;
  pending_syncs: number;
  last_sync_at?: string;
  health: {
    backend: boolean;
    database: boolean;
    redis: boolean;
  };
}

export interface SyncStatus {
  is_running: boolean;
  current_job_id?: string;
  started_at?: string;
  status: 'idle' | 'running' | 'failed' | 'completed';
  last_sync?: SyncRecord;
}

export interface SyncRecord {
  id: number;
  sync_type: string;
  started_at: string;
  completed_at?: string;
  duration_seconds?: number;
  new_packages: number;
  updated_packages: number;
  downloads: number;
  failures: number;
  status: 'running' | 'completed' | 'failed';
  error_message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface PackageSearchParams {
  q?: string;
  category?: string;
  destination?: string;
  status?: string;
  page?: number;
  page_size?: number;
}

// ──────────────────────────── Axios Client Setup ──────────────────────────────

const getAuthHeader = (): Record<string, string> => {
  const credentials = localStorage.getItem('admin_credentials');
  if (credentials) {
    return { Authorization: `Basic ${credentials}` };
  }
  return {};
};

const createApiClient = (): AxiosInstance => {
  const client = axios.create({
    baseURL: '',
    headers: {
      'Content-Type': 'application/json',
    },
    timeout: 30000,
  });

  client.interceptors.request.use((config) => {
    const authHeaders = getAuthHeader();
    Object.assign(config.headers, authHeaders);
    return config;
  });

  client.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.response?.status === 401) {
        localStorage.removeItem('admin_credentials');
        window.location.href = '/login';
      }
      return Promise.reject(error);
    }
  );

  return client;
};

export const apiClient = createApiClient();

// ──────────────────────────── API Functions ───────────────────────────────────

export const fetchHealth = async (): Promise<HealthResponse> => {
  const { data } = await apiClient.get<HealthResponse>('/health');
  return data;
};

export const fetchPackages = async (
  params?: PackageSearchParams
): Promise<PaginatedResponse<TourPackage>> => {
  const { data } = await apiClient.get<PaginatedResponse<TourPackage>>('/api/packages', {
    params,
  });
  return data;
};

export const fetchPackage = async (id: number): Promise<TourPackage> => {
  const { data } = await apiClient.get<TourPackage>(`/api/packages/${id}`);
  return data;
};

export const searchPackages = async (
  q?: string,
  category?: string,
  destination?: string
): Promise<TourPackage[]> => {
  const { data } = await apiClient.get<TourPackage[]>('/api/packages/search', {
    params: { q, category, destination },
  });
  return data;
};

export const fetchDocuments = async (params?: {
  extraction_status?: string;
  package_code?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<PackageDocument>> => {
  const { data } = await apiClient.get<PaginatedResponse<PackageDocument>>(
    '/api/admin/documents',
    { params }
  );
  return data;
};

export const fetchExtractionResults = async (params?: {
  status?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<ExtractionResult>> => {
  const { data } = await apiClient.get<PaginatedResponse<ExtractionResult>>(
    '/api/admin/extraction-results',
    { params }
  );
  return data;
};

export const fetchStats = async (): Promise<AdminStats> => {
  const { data } = await apiClient.get<AdminStats>('/api/admin/stats');
  return data;
};

export const triggerSync = async (): Promise<{ message: string; job_id: string }> => {
  const { data } = await apiClient.post<{ message: string; job_id: string }>(
    '/api/admin/sync'
  );
  return data;
};

export const fetchSyncStatus = async (): Promise<SyncStatus> => {
  const { data } = await apiClient.get<SyncStatus>('/api/admin/sync/status');
  return data;
};

export const fetchSyncHistory = async (params?: {
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<SyncRecord>> => {
  const { data } = await apiClient.get<PaginatedResponse<SyncRecord>>(
    '/api/admin/sync/history',
    { params }
  );
  return data;
};

export const reprocessPackage = async (id: number): Promise<{ message: string }> => {
  const { data } = await apiClient.post<{ message: string }>(
    `/api/admin/packages/${id}/reprocess`
  );
  return data;
};

export const verifyCredentials = async (
  username: string,
  password: string
): Promise<boolean> => {
  try {
    const credentials = btoa(`${username}:${password}`);
    const { data } = await apiClient.get('/api/admin/stats', {
      headers: { Authorization: `Basic ${credentials}` },
    });
    return true;
  } catch {
    return false;
  }
};

export interface ChatMessageResponse {
  phone: string;
  user_message: string;
  bot_response: string;
  selected_package_id?: string | null;
  selected_package_name?: string | null;
  mock_mode?: boolean;
  timestamp: string;
}

export const sendChatMessage = async (
  phone: string,
  message: string
): Promise<ChatMessageResponse> => {
  const { data } = await apiClient.post<ChatMessageResponse>('/api/mock/message', {
    phone,
    message,
  });
  return data;
};

export const resetChatSession = async (phone: string): Promise<void> => {
  await apiClient.post('/api/mock/reset', { phone });
};
