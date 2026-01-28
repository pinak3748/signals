/**
 * Base API client with config-based approach
 * Handles URL parameter substitution, query strings, and error handling
 */

import { getEndpointConfig } from './config';
import type { ApiError } from './types';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

// Log API base URL on module load (for debugging)
if (typeof window !== 'undefined') {
  console.log('[API Client] Initialized with API_BASE_URL:', API_BASE_URL);
  console.log(
    '[API Client] NEXT_PUBLIC_API_URL env var:',
    process.env.NEXT_PUBLIC_API_URL
  );
}

export interface ApiCallOptions {
  resource: string;
  action: string;
  params?: Record<string, unknown>;
  body?: Record<string, unknown>;
  signal?: AbortSignal;
}

export interface ApiResponse<T> {
  data: T;
  status: number;
  statusText: string;
}

/**
 * Replace URL path parameters (e.g., :id) with actual values
 */
function replacePathParams(
  url: string,
  params: Record<string, unknown>
): string {
  let result = url;
  for (const [key, value] of Object.entries(params)) {
    result = result.replace(`:${key}`, String(value));
  }
  return result;
}

/**
 * Build query string from params object
 */
function buildQueryString(params: Record<string, unknown>): string {
  const searchParams = new URLSearchParams();

  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) {
      if (Array.isArray(value)) {
        // Handle array values (e.g., tags) - join with comma for backend
        searchParams.append(key, value.join(','));
      } else {
        searchParams.append(key, String(value));
      }
    }
  }

  const queryString = searchParams.toString();
  return queryString ? `?${queryString}` : '';
}

/**
 * Generic API call function using config-based approach
 */
export async function apiCall<T>(
  options: ApiCallOptions
): Promise<ApiResponse<T>> {
  const { resource, action, params = {}, body, signal } = options;

  // Get endpoint configuration
  const config = getEndpointConfig(resource, action);

  // Separate path params from query params
  const pathParams: Record<string, unknown> = {};
  const queryParams: Record<string, unknown> = { ...params };

  // Extract path parameters from config
  if (config.params) {
    for (const param of config.params) {
      if (config.url.includes(`:${param}`)) {
        // This is a path parameter
        if (params[param] !== undefined) {
          pathParams[param] = params[param];
          delete queryParams[param];
        }
      }
    }
  }

  // Replace path parameters in URL
  let url = replacePathParams(config.url, pathParams);

  // Add query string for GET requests or if query params exist
  if (config.method === 'GET' && Object.keys(queryParams).length > 0) {
    url += buildQueryString(queryParams);
  }

  const fullUrl = `${API_BASE_URL}${url}`;

  // Debug logging
  console.log('[API Client] Making request:', {
    method: config.method,
    url: fullUrl,
    params,
    body,
    apiBaseUrl: API_BASE_URL,
  });

  // Prepare fetch options
  const fetchOptions: RequestInit = {
    method: config.method,
    headers: {
      'Content-Type': 'application/json',
    },
    signal,
  };

  // Add body for POST/PUT/PATCH requests
  if (
    (config.method === 'POST' ||
      config.method === 'PUT' ||
      config.method === 'PATCH') &&
    body
  ) {
    fetchOptions.body = JSON.stringify(body);
  }

  try {
    console.log('[API Client] Fetching:', fullUrl);
    const response = await fetch(fullUrl, fetchOptions);
    console.log(
      '[API Client] Response status:',
      response.status,
      response.statusText
    );

    // Parse response
    let data: T;
    const contentType = response.headers.get('content-type');
    if (contentType?.includes('application/json')) {
      data = await response.json();
    } else {
      // Fallback for non-JSON responses
      data = (await response.text()) as unknown as T;
    }

    // Handle error responses
    if (!response.ok) {
      console.error('[API Client] Error response:', {
        status: response.status,
        statusText: response.statusText,
        data,
      });
      const error: ApiError = {
        detail:
          typeof data === 'object' && data !== null && 'detail' in data
            ? String((data as { detail: string }).detail)
            : `API request failed with status ${response.status}`,
        status_code: response.status,
      };
      throw error;
    }

    console.log('[API Client] Success:', {
      status: response.status,
      dataCount: Array.isArray(data) ? data.length : typeof data,
    });
    return {
      data,
      status: response.status,
      statusText: response.statusText,
    };
  } catch (error) {
    // Handle network errors or abort signals
    console.error('[API Client] Request failed:', error);
    if (error instanceof Error) {
      if (error.name === 'AbortError') {
        throw new Error('Request was aborted');
      }
      // Log network errors
      if (
        error.message.includes('Failed to fetch') ||
        error.message.includes('NetworkError')
      ) {
        console.error(
          '[API Client] Network error - check if backend is running at:',
          API_BASE_URL
        );
      }
      throw error;
    }
    throw error;
  }
}

/**
 * Type-safe API call wrapper for specific endpoints
 */
export function createApiCall<T>(resource: string, action: string) {
  return (
    params?: Record<string, unknown>,
    body?: Record<string, unknown>,
    signal?: AbortSignal
  ): Promise<T> => {
    return apiCall<T>({
      resource,
      action,
      params,
      body,
      signal,
    }).then((response) => response.data);
  };
}
