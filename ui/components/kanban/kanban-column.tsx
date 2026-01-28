'use client';

import { useDroppable } from '@dnd-kit/core';
import {
  SortableContext,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { MoreVertical } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { SortableTaskCard } from './sortable-task-card';
import type { KanbanColumnProps } from './types';

export function KanbanColumn({
  column,
  tasks,
  columnId,
  onAssign,
  onDelete,
  onCardClick,
  onCreateTask: _onCreateTask,
  users,
  projects: _projects,
  getInitials,
}: KanbanColumnProps) {
  const taskIds = tasks.map((t) => t.task_id);
  const { setNodeRef } = useDroppable({
    id: columnId,
  });

  const ColumnIcon = column.icon;

  return (
    <div className="flex min-h-[800px] flex-col rounded-2xl bg-[#f8f9fa] p-4">
      {/* Column Header */}
      <div className="mb-6 flex items-center justify-between px-1">
        <div className="flex items-center gap-2">
          <ColumnIcon className="text-muted-foreground h-4 w-4" />
          <h2 className="text-sm font-semibold text-[#1a1d21]">
            {column.label}
          </h2>
          <span className="text-muted-foreground ml-1 text-xs">
            {tasks.length}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="text-muted-foreground h-8 w-8"
          >
            <MoreVertical className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Task Cards */}
      <div ref={setNodeRef} className="flex-1">
        <SortableContext items={taskIds} strategy={verticalListSortingStrategy}>
          <div className="space-y-4">
            {tasks.map((task) => (
              <SortableTaskCard
                key={task.task_id}
                task={task}
                onAssign={onAssign}
                onDelete={onDelete}
                onCardClick={onCardClick}
                users={users}
                getInitials={getInitials}
              />
            ))}
            {tasks.length === 0 && (
              <div className="text-muted-foreground rounded-xl border-2 border-dashed bg-white/50 py-12 text-center text-xs">
                No tasks yet
              </div>
            )}
          </div>
        </SortableContext>
      </div>
    </div>
  );
}
