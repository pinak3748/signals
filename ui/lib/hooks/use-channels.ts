/**
 * React Query hooks for channels API
 */

import { useQuery } from '@tanstack/react-query';
import { createApiCall } from '@/lib/api/client';

export interface ChannelsResponse {
  channels: string[];
  count: number;
}

// Query key factory
export const channelKeys = {
  all: ['channels'] as const,
  list: () => [...channelKeys.all, 'list'] as const,
};

// API call function
const getChannels = createApiCall<ChannelsResponse>('channels', 'list');

/**
 * Hook to fetch list of channels
 */
export function useChannels() {
  return useQuery({
    queryKey: channelKeys.list(),
    queryFn: async () => {
      return await getChannels();
    },
    staleTime: 5 * 60 * 1000, // Cache for 5 minutes
  });
}
