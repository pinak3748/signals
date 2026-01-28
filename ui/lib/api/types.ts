/**
 * TypeScript types for API responses
 * Based on FastAPI backend models
 */

export type SenderType = 'internal' | 'external';
export type Priority = 'urgent' | 'high' | 'medium' | 'low';
export type MessageType =
  | 'action_request'
  | 'decision'
  | 'update'
  | 'question'
  | 'complaint'
  | 'bug_report'
  | 'information'
  | 'discussion'
  | 'irrelevant';
export type Actionability = 'action' | 'reply' | 'both' | 'none';
export type Sentiment = 'positive' | 'neutral' | 'negative' | 'frustrated';
export type SourceType = 'slack' | 'email' | 'whatsapp' | 'call';
export type SignalStatus = 'active' | 'done' | 'ignored' | 'to_do';

export interface Signal {
  signal_id: string;
  source_type: SourceType;
  aggregated_text: string;
  message_count: number;
  channel_id: string;
  channel_name: string;
  sender_id: string;
  sender_name: string;
  sender_type: SenderType;
  first_message_timestamp: string;
  last_message_timestamp: string;
  created_at: string;
  priority: Priority;
  needs_reply: boolean;
  message_type?: MessageType | null;
  actionability?: Actionability | null;
  extracted_tasks?: Task[] | null;
  sentiment?: Sentiment | null;
  thread_id?: string | null;
  project_name?: string | null;
  tags?: string[] | null;
  extra_metadata?: Record<string, unknown> | null;
  slack_message_link?: string | null;
  email_message_link?: string | null;
  links?: string[] | null;
  is_file?: boolean;
  draft_reply?: string | null;
  status?: SignalStatus;
}

export interface SignalListResponse {
  count: number;
  signals: Signal[];
}

export interface SignalStats {
  total_signals: number;
  active_signals?: number;
  done_signals?: number;
  ignored_signals?: number;
  external_signals: number;
  internal_signals: number;
  signals_needing_reply: number;
  priority_breakdown: Record<Priority, number>;
  source_breakdown?: Record<string, number>;
  storage_type?: string;
  cache_size?: number;
  max_capacity?: number;
  usage_percent?: number;
}

export interface GetSignalsParams {
  limit?: number;
  sender_type?: SenderType;
  priority?: Priority;
  needs_reply?: boolean;
  project_name?: string;
  tags?: string[] | string; // Can be array or comma-separated string
  status?: SignalStatus;
}

export interface ApiError {
  detail: string;
  status_code?: number;
}

// Task types
export type TaskStatus = 'backlog' | 'in_progress' | 'done';

export interface Task {
  task_id: string;
  title: string;
  description: string;
  priority: Priority;
  status: TaskStatus;
  progress: number; // 0-100
  assignee_id?: string | null;
  assignee_name?: string | null;
  signal_id: string;
  project_name?: string | null;
  attachments_count: number;
  comments_count: number;
  created_at: string;
  updated_at: string;
}

export interface TaskListResponse {
  count: number;
  tasks: Task[];
}

export interface TaskStats {
  total_tasks: number;
  priority_breakdown: Record<Priority, number>;
  tasks_with_signals: number;
  tasks_without_signals: number;
}

export interface CreateTaskParams {
  title: string;
  description?: string;
  priority?: Priority;
  signal_id?: string;
  project_name?: string;
  status?: TaskStatus;
  progress?: number;
}

export interface UpdateTaskParams {
  title?: string;
  description?: string;
  priority?: Priority;
  status?: TaskStatus;
  progress?: number;
  assignee_id?: string | null;
  assignee_name?: string | null;
  project_name?: string | null;
  attachments_count?: number;
  comments_count?: number;
}

export interface GetTasksParams {
  limit?: number;
  signal_id?: string;
  priority?: Priority;
  status?: TaskStatus;
  project_name?: string;
  assignee_id?: string;
  channel_name?: string;
}

export interface User {
  id: string;
  name: string;
  real_name: string;
  display_name: string;
  email?: string | null;
}

export interface UsersResponse {
  users: User[];
  count: number;
}

// Signal status update response
export interface SignalStatusUpdateResponse {
  status: string;
  signal_id: string;
  new_status: SignalStatus;
  signal?: Signal;
  task?: Task; // Backward compatibility - single task (deprecated, use tasks array)
  tasks?: Task[]; // Array of created tasks
  task_count?: number; // Number of tasks created
  message?: string;
}

// Send reply request
export interface SendReplyRequest {
  reply_text?: string;
  use_draft_reply?: boolean;
}

// Send reply response
export interface SendReplyResponse {
  success: boolean;
  message: string;
  signal_id: string;
  channel: string;
  thread_id?: string | null;
  slack_message_ts: string;
  reply_text: string;
}
