/**
 * React Query hooks for tasks API
 * Uses config-based API client
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiCall, createApiCall } from '@/lib/api/client';
import type {
  CreateTaskParams,
  GetTasksParams,
  Task,
  TaskListResponse,
  TaskStats,
  UpdateTaskParams,
} from '@/lib/api/types';

// Query key factory pattern for consistent cache keys
export const taskKeys = {
  all: ['tasks'] as const,
  lists: () => [...taskKeys.all, 'list'] as const,
  list: (filters?: GetTasksParams) => [...taskKeys.lists(), filters] as const,
  details: () => [...taskKeys.all, 'detail'] as const,
  detail: (id: string) => [...taskKeys.details(), id] as const,
  stats: () => [...taskKeys.all, 'stats'] as const,
};

// API call functions
const getTasks = createApiCall<TaskListResponse>('tasks', 'list');
const getTask = createApiCall<Task>('tasks', 'get');
const getTaskStats = createApiCall<TaskStats>('tasks', 'stats');

/**
 * Hook to fetch list of tasks with optional filters
 */
export function useTasks(params?: GetTasksParams) {
  return useQuery({
    queryKey: taskKeys.list(params),
    queryFn: async () => {
      return await getTasks(
        params as unknown as Record<string, unknown> | undefined
      );
    },
    enabled: true,
  });
}

/**
 * Hook to fetch a single task by ID
 */
export function useTask(taskId: string | undefined) {
  return useQuery({
    queryKey: taskKeys.detail(taskId ?? ''),
    queryFn: () => getTask({ id: taskId! }),
    enabled: !!taskId,
  });
}

/**
 * Hook to fetch task statistics
 */
export function useTaskStats() {
  return useQuery({
    queryKey: taskKeys.stats(),
    queryFn: () => getTaskStats(),
    staleTime: 30 * 1000, // Stats can be cached for 30 seconds
  });
}

/**
 * Hook to invalidate tasks cache
 */
export function useInvalidateTasks() {
  const queryClient = useQueryClient();

  return {
    invalidateAll: () =>
      queryClient.invalidateQueries({ queryKey: taskKeys.all }),
    invalidateList: () =>
      queryClient.invalidateQueries({ queryKey: taskKeys.lists() }),
    invalidateDetail: (id: string) =>
      queryClient.invalidateQueries({ queryKey: taskKeys.detail(id) }),
  };
}

/**
 * Hook to create a task
 */
export function useCreateTask() {
  const { invalidateAll } = useInvalidateTasks();

  return useMutation({
    mutationFn: async (taskData: CreateTaskParams): Promise<Task> => {
      const response = await apiCall<Task>({
        resource: 'tasks',
        action: 'create',
        body: taskData as unknown as Record<string, unknown>,
      });
      return response.data;
    },
    onSuccess: () => {
      invalidateAll();
    },
  });
}

/**
 * Hook to update a task
 */
export function useUpdateTask() {
  const { invalidateAll, invalidateDetail } = useInvalidateTasks();

  return useMutation({
    mutationFn: async ({
      taskId,
      updates,
    }: {
      taskId: string;
      updates: UpdateTaskParams;
    }): Promise<Task> => {
      const response = await apiCall<Task>({
        resource: 'tasks',
        action: 'update',
        params: { id: taskId },
        body: updates as unknown as Record<string, unknown>,
      });
      return response.data;
    },
    onSuccess: (data) => {
      invalidateDetail(data.task_id);
      invalidateAll();
    },
  });
}

/**
 * Hook to delete a task
 */
export function useDeleteTask() {
  const { invalidateAll } = useInvalidateTasks();

  return useMutation({
    mutationFn: async (taskId: string): Promise<void> => {
      await apiCall({
        resource: 'tasks',
        action: 'delete',
        params: { id: taskId },
      });
    },
    onSuccess: () => {
      invalidateAll();
    },
  });
}
