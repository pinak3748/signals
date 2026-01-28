/**
 * API endpoint configurations
 * Single source of truth for all API endpoints
 */

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface EndpointConfig {
  method: HttpMethod;
  url: string;
  params?: string[]; // Query parameters or URL path parameters
  bodyParams?: string[]; // Body parameters for POST/PUT/PATCH
}

export interface ApiConfig {
  [resource: string]: {
    [action: string]: EndpointConfig;
  };
}

export const apiConfig: ApiConfig = {
  signals: {
    list: {
      method: 'GET',
      url: '/api/signals',
      params: [
        'limit',
        'sender_type',
        'priority',
        'needs_reply',
        'project_name',
        'tags',
        'status',
      ],
    },
    get: {
      method: 'GET',
      url: '/api/signals/:id',
      params: ['id'],
    },
    urgent: {
      method: 'GET',
      url: '/api/signals/urgent/list',
      params: ['limit'],
    },
    stats: {
      method: 'GET',
      url: '/api/signals/stats',
    },
    updateStatus: {
      method: 'PATCH',
      url: '/api/signals/:id/status',
      params: ['id'],
      bodyParams: ['status'],
    },
    sendReply: {
      method: 'POST',
      url: '/api/signals/:id/reply',
      params: ['id'],
      bodyParams: ['reply_text', 'use_draft_reply'],
    },
  },
  factory: {
    stats: {
      method: 'GET',
      url: '/api/factory/stats',
    },
  },
  processor: {
    start: {
      method: 'POST',
      url: '/api/processor/start',
    },
    stop: {
      method: 'POST',
      url: '/api/processor/stop',
    },
    status: {
      method: 'GET',
      url: '/api/processor/status',
    },
  },
  historical: {
    process: {
      method: 'POST',
      url: '/api/historical/process',
      bodyParams: [
        'channel',
        'start_date',
        'end_date',
        'batch_size',
        'batch_delay_seconds',
      ],
    },
    status: {
      method: 'GET',
      url: '/api/historical/status/:job_id',
      params: ['job_id'],
    },
  },
  tasks: {
    list: {
      method: 'GET',
      url: '/api/tasks',
      params: [
        'limit',
        'signal_id',
        'priority',
        'status',
        'project_name',
        'assignee_id',
        'channel_name',
      ],
    },
    get: {
      method: 'GET',
      url: '/api/tasks/:id',
      params: ['id'],
    },
    create: {
      method: 'POST',
      url: '/api/tasks',
      bodyParams: [
        'title',
        'description',
        'priority',
        'signal_id',
        'project_name',
        'status',
        'progress',
      ],
    },
    update: {
      method: 'PATCH',
      url: '/api/tasks/:id',
      params: ['id'],
      bodyParams: [
        'title',
        'description',
        'priority',
        'status',
        'progress',
        'assignee_id',
        'assignee_name',
        'project_name',
        'attachments_count',
        'comments_count',
      ],
    },
    delete: {
      method: 'DELETE',
      url: '/api/tasks/:id',
      params: ['id'],
    },
    stats: {
      method: 'GET',
      url: '/api/tasks/stats',
    },
  },
  users: {
    list: {
      method: 'GET',
      url: '/api/users',
    },
  },
  channels: {
    list: {
      method: 'GET',
      url: '/api/channels',
    },
  },
};

/**
 * Type-safe helper to get endpoint config
 */
export function getEndpointConfig(
  resource: string,
  action: string
): EndpointConfig {
  const config = apiConfig[resource]?.[action];
  if (!config) {
    throw new Error(`No config found for ${resource}.${action}`);
  }
  return config;
}
