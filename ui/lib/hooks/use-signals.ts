/**
 * React Query hooks for signals API
 * Uses config-based API client
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiCall, createApiCall } from '@/lib/api/client';
import type {
  GetSignalsParams,
  SendReplyResponse,
  Signal,
  SignalListResponse,
  SignalStats,
  SignalStatusUpdateResponse,
} from '@/lib/api/types';

// Query key factory pattern for consistent cache keys
export const signalKeys = {
  all: ['signals'] as const,
  lists: () => [...signalKeys.all, 'list'] as const,
  list: (filters?: GetSignalsParams) =>
    [...signalKeys.lists(), filters] as const,
  details: () => [...signalKeys.all, 'detail'] as const,
  detail: (id: string) => [...signalKeys.details(), id] as const,
  urgent: () => [...signalKeys.all, 'urgent'] as const,
  stats: () => [...signalKeys.all, 'stats'] as const,
};

// API call functions
const getSignals = createApiCall<SignalListResponse>('signals', 'list');
const getSignal = createApiCall<Signal>('signals', 'get');
const getUrgentSignals = createApiCall<SignalListResponse>('signals', 'urgent');
const getSignalStats = createApiCall<SignalStats>('signals', 'stats');

/**
 * Hook to fetch list of signals with optional filters
 * By default, filters out "done" and "ignored" signals
 */
export function useSignals(params?: GetSignalsParams) {
  // Filter out done and ignored signals by default
  // Remove undefined values to ensure consistent query keys
  const filteredParams: Record<string, unknown> = {};
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null) {
        filteredParams[key] = value;
      }
    });
  }

  console.log('[useSignals] Hook called with params:', filteredParams);

  const queryKey = signalKeys.list(filteredParams);
  console.log('[useSignals] Query key:', queryKey);

  const queryResult = useQuery({
    queryKey,
    queryFn: async () => {
      console.log(
        '[useSignals] Query function executing, calling getSignals...'
      );
      try {
        const response = await getSignals(filteredParams);
        console.log('[useSignals] getSignals response received:', {
          count: response.count,
          signalsCount: response.signals?.length,
        });
        // Filter out done and ignored signals
        const filteredSignals = response.signals.filter(
          (signal) => signal.status !== 'done' && signal.status !== 'ignored'
        );
        return {
          ...response,
          signals: filteredSignals,
          count: filteredSignals.length,
        };
      } catch (error) {
        console.error('[useSignals] Error in queryFn:', error);
        throw error;
      }
    },
    enabled: true,
    staleTime: 30 * 1000, // 30 seconds - signals are time-sensitive
    gcTime: 5 * 60 * 1000, // 5 minutes - keep unused data in cache
  });

  console.log('[useSignals] Query state:', {
    isLoading: queryResult.isLoading,
    isFetching: queryResult.isFetching,
    isError: queryResult.isError,
    error: queryResult.error,
    dataStatus: queryResult.data ? 'has data' : 'no data',
    fetchStatus: queryResult.fetchStatus,
    status: queryResult.status,
  });

  return queryResult;
}

/**
 * Hook to fetch a single signal by ID
 */
export function useSignal(signalId: string | undefined) {
  return useQuery({
    queryKey: signalKeys.detail(signalId ?? ''),
    queryFn: () => getSignal({ id: signalId! }),
    enabled: !!signalId,
  });
}

/**
 * Hook to fetch urgent signals (external messages needing reply)
 */
export function useUrgentSignals(limit?: number) {
  return useQuery({
    queryKey: signalKeys.urgent(),
    queryFn: () => getUrgentSignals({ limit }),
  });
}

/**
 * Hook to fetch signal statistics
 */
export function useSignalStats() {
  return useQuery({
    queryKey: signalKeys.stats(),
    queryFn: () => getSignalStats(),
    staleTime: 30 * 1000, // Stats can be cached for 30 seconds
  });
}

/**
 * Hook to invalidate signals cache
 * Useful after mutations or manual refreshes
 */
export function useInvalidateSignals() {
  const queryClient = useQueryClient();

  return {
    invalidateAll: () =>
      queryClient.invalidateQueries({ queryKey: signalKeys.all }),
    invalidateList: () =>
      queryClient.invalidateQueries({ queryKey: signalKeys.lists() }),
    invalidateDetail: (id: string) =>
      queryClient.invalidateQueries({ queryKey: signalKeys.detail(id) }),
  };
}

/**
 * Hook to update signal status
 */
export function useUpdateSignalStatus() {
  const { invalidateAll } = useInvalidateSignals();

  return useMutation({
    mutationFn: async ({
      signalId,
      status,
    }: {
      signalId: string;
      status: 'active' | 'done' | 'ignored' | 'to_do';
    }): Promise<SignalStatusUpdateResponse> => {
      const response = await apiCall<SignalStatusUpdateResponse>({
        resource: 'signals',
        action: 'updateStatus',
        params: { id: signalId },
        body: { status },
      });
      return response.data;
    },
    onSuccess: () => {
      // Invalidate all signal queries to refetch
      invalidateAll();
    },
  });
}

/**
 * Hook to send a reply to a signal
 */
export function useSendReply() {
  const { invalidateAll, invalidateDetail } = useInvalidateSignals();

  return useMutation({
    mutationFn: async ({
      signalId,
      replyText,
      useDraftReply = true,
    }: {
      signalId: string;
      replyText?: string;
      useDraftReply?: boolean;
    }): Promise<SendReplyResponse> => {
      const body: Record<string, unknown> = {};
      if (replyText) {
        body.reply_text = replyText;
      }
      body.use_draft_reply = useDraftReply;

      const response = await apiCall<SendReplyResponse>({
        resource: 'signals',
        action: 'sendReply',
        params: { id: signalId },
        body,
      });
      return response.data;
    },
    onSuccess: (data, variables) => {
      // Invalidate the specific signal and all signals list
      invalidateDetail(variables.signalId);
      invalidateAll();
    },
  });
}
