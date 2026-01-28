'use client';

import { PeopleDirectory } from '@/components/people-directory';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import type { Task, User } from '@/lib/api/types';

interface AssignTaskDialogProps {
  task: Task | null;
  isOpen: boolean;
  onClose: () => void;
  onAssign: (taskId: string, user: User) => void;
}

export function AssignTaskDialog({
  task,
  isOpen,
  onClose,
  onAssign,
}: AssignTaskDialogProps) {
  if (!task) return null;

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Assign Task</DialogTitle>
        </DialogHeader>
        <PeopleDirectory
          onSelectUser={(user) => {
            onAssign(task.task_id, user);
          }}
          showLogo
        />
      </DialogContent>
    </Dialog>
  );
}
