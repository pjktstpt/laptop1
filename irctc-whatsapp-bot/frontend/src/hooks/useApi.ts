import { useQuery, useMutation, useQueryClient, keepPreviousData } from '@tanstack/react-query';
import {
  fetchHealth,
  fetchPackages,
  fetchPackage,
  fetchDocuments,
  fetchExtractionResults,
  fetchStats,
  triggerSync,
  fetchSyncStatus,
  fetchSyncHistory,
  reprocessPackage,
  PackageSearchParams,
  HealthResponse,
  TourPackage,
  PackageDocument,
  ExtractionResult,
  AdminStats,
  SyncStatus,
  SyncRecord,
  PaginatedResponse,
} from '../services/api';

// ─────────────────────────── Health ─────────────────────────────────────────

export const useHealth = () => {
  return useQuery<HealthResponse, Error>({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: 30000,
    retry: 2,
  });
};

// ─────────────────────────── Packages ───────────────────────────────────────

export const usePackages = (filters?: PackageSearchParams) => {
  return useQuery<PaginatedResponse<TourPackage>, Error>({
    queryKey: ['packages', filters],
    queryFn: () => fetchPackages(filters),
    placeholderData: keepPreviousData,
  });
};

export const usePackage = (id: number | null) => {
  return useQuery<TourPackage, Error>({
    queryKey: ['package', id],
    queryFn: () => fetchPackage(id!),
    enabled: id !== null && id !== undefined,
  });
};

// ─────────────────────────── Documents ──────────────────────────────────────

export const useDocuments = (params?: {
  extraction_status?: string;
  package_code?: string;
  page?: number;
  page_size?: number;
}) => {
  return useQuery<PaginatedResponse<PackageDocument>, Error>({
    queryKey: ['documents', params],
    queryFn: () => fetchDocuments(params),
    placeholderData: keepPreviousData,
  });
};

// ─────────────────────────── Extraction ─────────────────────────────────────

export const useExtractionResults = (params?: {
  status?: string;
  page?: number;
  page_size?: number;
}) => {
  return useQuery<PaginatedResponse<ExtractionResult>, Error>({
    queryKey: ['extraction-results', params],
    queryFn: () => fetchExtractionResults(params),
    placeholderData: keepPreviousData,
  });
};

// ─────────────────────────── Stats ──────────────────────────────────────────

export const useStats = () => {
  return useQuery<AdminStats, Error>({
    queryKey: ['stats'],
    queryFn: fetchStats,
    refetchInterval: 30000,
  });
};

// ─────────────────────────── Sync ───────────────────────────────────────────

export const useSyncStatus = () => {
  return useQuery<SyncStatus, Error>({
    queryKey: ['sync-status'],
    queryFn: fetchSyncStatus,
    refetchInterval: 10000,
  });
};

export const useSyncHistory = (params?: { page?: number; page_size?: number }) => {
  return useQuery<PaginatedResponse<SyncRecord>, Error>({
    queryKey: ['sync-history', params],
    queryFn: () => fetchSyncHistory(params),
    placeholderData: keepPreviousData,
  });
};

export const useTriggerSync = () => {
  const queryClient = useQueryClient();
  return useMutation<{ message: string; job_id: string }, Error, void>({
    mutationFn: triggerSync,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sync-status'] });
      queryClient.invalidateQueries({ queryKey: ['sync-history'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
    },
  });
};

export const useReprocessPackage = () => {
  const queryClient = useQueryClient();
  return useMutation<{ message: string }, Error, number>({
    mutationFn: reprocessPackage,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['extraction-results'] });
    },
  });
};
