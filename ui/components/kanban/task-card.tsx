'use client';

import { Calendar, Flag, Trash2, UserPlus } from 'lucide-react';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { priorityColors } from './constants';
import type { TaskCardProps } from './types';

export function TaskCard({
  task,
  isDragging,
  onAssign,
  onDelete,
  onCardClick,
  users,
  getInitials,
}: TaskCardProps) {
  const assignee = users.find((u) => u.id === task.assignee_id);
  const priorityInfo = priorityColors[task.priority] || priorityColors.medium;
  const date = new Date(task.created_at);
  const formattedDate = date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  });

  return (
    <div
      onClick={() => onCardClick(task)}
      className={`group relative cursor-pointer rounded-xl border border-transparent bg-white p-5 shadow-[0_8px_30px_rgb(0,0,0,0.04)] transition-all duration-300 hover:border-blue-50/50 hover:shadow-[0_8px_30px_rgb(0,0,0,0.08)] ${
        isDragging ? 'scale-95 opacity-50' : 'scale-100 opacity-100'
      }`}
    >
      {/* Top Row: Date and Priority */}
      <div className="mb-4 flex items-center justify-between">
        <div className="text-muted-foreground/60 flex items-center gap-1.5">
          <Calendar className="h-3.5 w-3.5" />
          <span className="text-[11px] font-semibold tracking-wider uppercase">
            {formattedDate}
          </span>
        </div>
        <div className="flex flex-row-reverse items-center gap-1.5">
          <div
            className={`flex items-center gap-1.5 rounded-md px-2 py-0.5 ${priorityInfo.bg} ${priorityInfo.text}`}
          >
            <Flag className={`h-3 w-3 ${priorityInfo.icon} fill-current`} />
            <span className="text-[10px] font-bold tracking-tight uppercase">
              {task.priority}
            </span>
          </div>
          <div
            className="cursor-pointer rounded-full transition-all duration-300 hover:ring-4 hover:ring-blue-50"
            onClick={(e) => {
              e.stopPropagation();
              onAssign(task);
            }}
          >
            {assignee ? (
              <Avatar className="h-7 w-7 border-2 border-white shadow-sm">
                <AvatarFallback className="bg-gray-50 text-[10px] font-bold text-gray-500">
                  {getInitials(
                    assignee.display_name || assignee.real_name || assignee.name
                  )}
                </AvatarFallback>
              </Avatar>
            ) : (
              <div className="flex h-7 w-7 items-center justify-center rounded-full border border-dashed border-gray-200 bg-gray-50/50 text-gray-400 transition-all duration-300 hover:border-blue-200 hover:bg-white hover:text-blue-500">
                <UserPlus className="h-3.5 w-3.5" />
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Middle Row: Title and Project */}
      <div className="">
        <h3 className="mb-1.5 line-clamp-3 text-[15px] leading-snug font-semibold text-[#1a1d21]">
          {task.title}
        </h3>
        <div className="text-muted-foreground/70 flex items-center gap-1.5 text-[12px]">
          <span>Channel: </span>
          <span className="font-medium">{task.project_name || 'Internal'}</span>
        </div>
      </div>

      {/* Absolute positioned actions (visible on hover) */}
      <div className="absolute top-2 right-2 opacity-0 transition-opacity group-hover:opacity-100">
        <Button
          variant="ghost"
          size="icon"
          className="h-7 w-7 cursor-pointer text-gray-400 hover:text-red-500"
          onClick={(e) => {
            e.stopPropagation();
            onDelete(task.task_id);
          }}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}
