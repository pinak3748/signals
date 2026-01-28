'use client';

import { MessageSquare, Paperclip, Trash2, UserPlus } from 'lucide-react';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import type { Task } from '@/lib/api/types';
import { priorityColors } from './constants';

interface TaskDetailDialogProps {
  task: Task | null;
  isOpen: boolean;
  onClose: () => void;
  onAssign: (task: Task) => void;
  onDelete: (taskId: string) => void;
  getInitials: (name: string) => string;
}

export function TaskDetailDialog({
  task,
  isOpen,
  onClose,
  onAssign,
  onDelete,
  getInitials,
}: TaskDetailDialogProps) {
  if (!task) return null;

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[80vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold">{task.title}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 pt-2">
          {/* Status and Priority */}
          <div className="flex flex-wrap items-center gap-3">
            <Badge variant="outline" className="capitalize">
              {task.status.replace('_', ' ')}
            </Badge>
            <Badge
              className={`${
                priorityColors[task.priority]?.bg || 'bg-gray-100'
              } ${priorityColors[task.priority]?.text || 'text-gray-600'}`}
            >
              {task.priority}
            </Badge>
            {task.project_name && (
              <Badge variant="secondary">{task.project_name}</Badge>
            )}
          </div>

          {/* Description */}
          {task.description && (
            <div className="space-y-2">
              <h3 className="text-muted-foreground text-sm font-semibold uppercase">
                Description
              </h3>
              <p className="text-sm leading-relaxed">{task.description}</p>
            </div>
          )}

          {/* Assignee */}
          <div className="space-y-2">
            <h3 className="text-muted-foreground text-sm font-semibold uppercase">
              Assignee
            </h3>
            {task.assignee_id && task.assignee_name ? (
              <div className="flex items-center gap-2">
                <Avatar className="h-8 w-8">
                  <AvatarFallback className="text-xs">
                    {getInitials(task.assignee_name)}
                  </AvatarFallback>
                </Avatar>
                <span className="text-sm font-medium">
                  {task.assignee_name}
                </span>
              </div>
            ) : (
              <div className="text-muted-foreground text-sm">Not assigned</div>
            )}
          </div>

          {/* Dates */}
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-1">
              <h3 className="text-muted-foreground text-xs font-semibold uppercase">
                Created
              </h3>
              <p className="text-sm">
                {new Date(task.created_at).toLocaleDateString('en-US', {
                  month: 'short',
                  day: 'numeric',
                  year: 'numeric',
                })}
              </p>
            </div>
            <div className="space-y-1">
              <h3 className="text-muted-foreground text-xs font-semibold uppercase">
                Updated
              </h3>
              <p className="text-sm">
                {new Date(task.updated_at).toLocaleDateString('en-US', {
                  month: 'short',
                  day: 'numeric',
                  year: 'numeric',
                })}
              </p>
            </div>
          </div>

          {/* Attachments and Comments */}
          {(task.attachments_count > 0 || task.comments_count > 0) && (
            <div className="flex items-center gap-4 pt-2">
              {task.attachments_count > 0 && (
                <div className="text-muted-foreground flex items-center gap-2 text-sm">
                  <Paperclip className="h-4 w-4" />
                  <span>{task.attachments_count} attachments</span>
                </div>
              )}
              {task.comments_count > 0 && (
                <div className="text-muted-foreground flex items-center gap-2 text-sm">
                  <MessageSquare className="h-4 w-4" />
                  <span>{task.comments_count} comments</span>
                </div>
              )}
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center gap-2 border-t pt-4">
            <Button
              variant="outline"
              onClick={() => {
                onClose();
                onAssign(task);
              }}
              className="gap-2"
            >
              <UserPlus className="h-4 w-4" />
              {task.assignee_id ? 'Reassign' : 'Assign'}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                onDelete(task.task_id);
                onClose();
              }}
              className="text-destructive hover:text-destructive gap-2"
            >
              <Trash2 className="h-4 w-4" />
              Delete
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
