import type { Priority } from '@/lib/api/types';

// Priority colors used across signal components
export const priorityColors: Record<string, string> = {
  low: 'bg-muted text-muted-foreground',
  medium: 'bg-blue-500/10 text-blue-500',
  high: 'bg-orange-500/10 text-orange-500',
  urgent: 'bg-red-500/10 text-red-500',
};

// Priority order for sorting
export const priorityOrder: Record<Priority, number> = {
  urgent: 0,
  high: 1,
  medium: 2,
  low: 3,
};

// Actionability order for grouping
export const ACTIONABILITY_ORDER: Record<string, number> = {
  'Action and Reply Needed': 0,
  'Reply Needed': 1,
  'Action Needed': 2,
  'No Action Needed': 3,
};

// Section colors for actionability groups
export const sectionColors: Record<string, string> = {
  'Action and Reply Needed': 'bg-orange-500/10 border-orange-500/20',
  'Reply Needed': 'bg-green-500/10 border-green-500/20',
  'Action Needed': 'bg-yellow-500/10 border-yellow-500/20',
  'No Action Needed': 'bg-blue-500/10 border-blue-500/20',
};

// Section dots for actionability groups
export const sectionDots: Record<string, string> = {
  'Action and Reply Needed': 'bg-orange-500',
  'Reply Needed': 'bg-green-500',
  'Action Needed': 'bg-yellow-500',
  'No Action Needed': 'bg-blue-500',
};
