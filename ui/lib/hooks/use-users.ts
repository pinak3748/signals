/**
 * React Query hooks for users API
 * Uses config-based API client
 */

import { useQuery } from '@tanstack/react-query';
import { createApiCall } from '@/lib/api/client';
import type { UsersResponse } from '@/lib/api/types';

// Query key factory pattern for consistent cache keys
export const userKeys = {
  all: ['users'] as const,
  list: () => [...userKeys.all, 'list'] as const,
};

// API call functions
const getUsers = createApiCall<UsersResponse>('users', 'list');

/**
 * Hook to fetch list of users (people directory)
 */
export function useUsers() {
  return useQuery({
    queryKey: userKeys.list(),
    queryFn: async () => {
      return await getUsers();
    },
    staleTime: 5 * 60 * 1000, // Cache for 5 minutes
  });
}
