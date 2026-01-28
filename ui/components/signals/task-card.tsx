'use client';

import { Check } from 'lucide-react';
import type { Task } from '@/lib/api/types';

interface TaskCardProps {
  task: Task;
}

const priorityDotColors: Record<string, string> = {
  low: 'bg-gray-400',
  medium: 'bg-blue-500',
  high: 'bg-orange-500',
  urgent: 'bg-red-500',
};

export function TaskCard({ task }: TaskCardProps) {
  const title = task.title || 'Untitled Task';
  const description = task.description || '';
  const priority = task.priority || 'medium';
  const completed = task.status === 'done';

  return (
    <div className="bg-card hover:bg-accent/50 rounded-lg border p-3 transition-colors">
      <div className="flex items-start gap-3">
        {/* Priority Dot */}
        <div
          className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
            priorityDotColors[priority] || priorityDotColors.medium
          }`}
        />

        {/* Content */}
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h4 className="text-foreground text-sm font-medium">{title}</h4>
            {completed && (
              <Check className="mt-0.5 h-4 w-4 shrink-0 text-green-600" />
            )}
          </div>
          {description && (
            <p className="text-muted-foreground mt-1.5 text-xs whitespace-pre-wrap">
              {description}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
