import { CheckCircle2, Circle, Layers, type LucideIcon } from 'lucide-react';
import type { TaskStatus } from '@/lib/api/types';

export const COLUMNS: { id: TaskStatus; label: string; icon: LucideIcon }[] = [
  { id: 'backlog', label: 'Backlog', icon: Layers },
  { id: 'in_progress', label: 'Active', icon: Circle },
  { id: 'done', label: 'Completed', icon: CheckCircle2 },
];

export const priorityColors: Record<
  string,
  { bg: string; text: string; icon: string }
> = {
  low: { bg: 'bg-gray-100', text: 'text-gray-600', icon: 'text-gray-400' },
  medium: { bg: 'bg-blue-50', text: 'text-blue-600', icon: 'text-blue-400' },
  high: {
    bg: 'bg-orange-50',
    text: 'text-orange-600',
    icon: 'text-orange-400',
  },
  urgent: { bg: 'bg-red-50', text: 'text-red-600', icon: 'text-red-400' },
};
