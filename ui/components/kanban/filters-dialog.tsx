'use client';

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';

interface FiltersDialogProps {
  isOpen: boolean;
  onClose: () => void;
  selectedProject: string | null;
  selectedChannel: string | null;
  onProjectChange: (project: string | null) => void;
  onChannelChange: (channel: string | null) => void;
  projects: string[];
  channels: string[];
}

export function FiltersDialog({
  isOpen,
  onClose,
  selectedProject,
  selectedChannel,
  onProjectChange,
  onChannelChange,
  projects,
  channels,
}: FiltersDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-[425px]">
        <DialogHeader>
          <DialogTitle>Filter Tasks</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 pt-4">
          <div className="space-y-2">
            <Label>Project</Label>
            <Select
              value={selectedProject || 'all'}
              onValueChange={(value) =>
                onProjectChange(value === 'all' ? null : value)
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="All Projects" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Projects</SelectItem>
                {projects.map((project) => (
                  <SelectItem key={project} value={project}>
                    {project}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label>Channel</Label>
            <Select
              value={selectedChannel || 'all'}
              onValueChange={(value) =>
                onChannelChange(value === 'all' ? null : value)
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="All Channels" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Channels</SelectItem>
                {channels.map((channel) => (
                  <SelectItem key={channel} value={channel}>
                    #{channel}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
