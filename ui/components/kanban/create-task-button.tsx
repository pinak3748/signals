'use client';

import { useState } from 'react';
import { Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { CreateTaskForm } from './create-task-form';
import type { CreateTaskButtonProps } from './types';

export function CreateTaskButton({
  columnId,
  onCreateTask,
  projects,
  variant = 'icon',
}: CreateTaskButtonProps) {
  const [open, setOpen] = useState(false);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {variant === 'icon' ? (
          <Button
            variant="ghost"
            size="icon"
            className="text-muted-foreground h-8 w-8 hover:text-[#1a1d21]"
          >
            <Plus className="h-4 w-4" />
          </Button>
        ) : (
          <Button
            variant="ghost"
            className="group h-12 w-full justify-start gap-3 rounded-xl bg-red-400 text-[#1a1d21] transition-all hover:bg-white hover:text-blue-600"
          >
            <Plus className="text-muted-foreground h-4 w-4 group-hover:text-blue-600" />
            <span className="text-sm font-semibold">Add project</span>
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-[425px]">
        <DialogHeader>
          <DialogTitle>Create New Task</DialogTitle>
        </DialogHeader>
        <CreateTaskForm
          defaultStatus={columnId}
          projects={projects}
          onCreate={async (taskData) => {
            await onCreateTask(taskData);
            setOpen(false);
          }}
        />
      </DialogContent>
    </Dialog>
  );
}
