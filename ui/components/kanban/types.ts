import type { LucideIcon } from 'lucide-react';
import type { Priority, Task, TaskStatus, User } from '@/lib/api/types';

export interface KanbanColumnProps {
  column: { id: TaskStatus; label: string; icon: LucideIcon };
  tasks: Task[];
  columnId: TaskStatus;
  onAssign: (task: Task) => void;
  onDelete: (taskId: string) => void;
  onCardClick: (task: Task) => void;
  onCreateTask: (taskData: {
    title: string;
    description?: string;
    priority: Priority;
    project_name?: string;
  }) => Promise<void>;
  users: User[];
  projects: string[];
  getInitials: (name: string) => string;
}

export interface TaskCardProps {
  task: Task;
  isDragging?: boolean;
  onAssign: (task: Task) => void;
  onDelete: (taskId: string) => void;
  onCardClick: (task: Task) => void;
  users: User[];
  getInitials: (name: string) => string;
}

export interface SortableTaskCardProps {
  task: Task;
  onAssign: (task: Task) => void;
  onDelete: (taskId: string) => void;
  onCardClick: (task: Task) => void;
  users: User[];
  getInitials: (name: string) => string;
}

export interface CreateTaskButtonProps {
  columnId: TaskStatus;
  onCreateTask: (taskData: {
    title: string;
    description?: string;
    priority: Priority;
    project_name?: string;
  }) => Promise<void>;
  projects: string[];
  variant?: 'icon' | 'full';
}

export interface CreateTaskFormProps {
  defaultStatus: TaskStatus;
  projects: string[];
  onCreate: (taskData: {
    title: string;
    description?: string;
    priority: Priority;
    project_name?: string;
    status: TaskStatus;
  }) => Promise<void>;
}
