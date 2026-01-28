'use client';

import { Filter, Search, UserPlus } from 'lucide-react';
import { PeopleDirectory } from '@/components/people-directory';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import type { User } from '@/lib/api/types';
import { FiltersDialog } from './filters-dialog';

interface KanbanHeaderProps {
  searchQuery: string;
  onSearchChange: (query: string) => void;
  users: User[];
  getInitials: (name: string) => string;
  filtersOpen: boolean;
  onFiltersOpenChange: (open: boolean) => void;
  peopleDirectoryOpen: boolean;
  onPeopleDirectoryOpenChange: (open: boolean) => void;
  selectedProject: string | null;
  selectedChannel: string | null;
  onProjectChange: (project: string | null) => void;
  onChannelChange: (channel: string | null) => void;
  projects: string[];
  channels: string[];
}

export function KanbanHeader({
  searchQuery,
  onSearchChange,
  users,
  getInitials,
  filtersOpen,
  onFiltersOpenChange,
  peopleDirectoryOpen,
  onPeopleDirectoryOpenChange,
  selectedProject,
  selectedChannel,
  onProjectChange,
  onChannelChange,
  projects,
  channels,
}: KanbanHeaderProps) {
  return (
    <div className="border-border bg-background/95 supports-backdrop-filter:bg-background/60 sticky top-0 z-50 border-b backdrop-blur">
      <div className="flex items-center justify-between px-6 py-3">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold">Kanban Board</h1>
          <div className="bg-border h-4 w-px" />
          <div className="flex items-center -space-x-2">
            {users.slice(0, 4).map((user) => (
              <Avatar
                key={user.id}
                className="border-background h-7 w-7 border-2"
              >
                <AvatarFallback className="text-[10px] font-bold">
                  {getInitials(
                    user.display_name || user.real_name || user.name
                  )}
                </AvatarFallback>
              </Avatar>
            ))}
            {users.length > 4 && (
              <div className="border-background bg-muted flex h-7 w-7 items-center justify-center rounded-full border-2 text-[10px] font-medium">
                +{users.length - 4}
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* Search */}
          <div className="relative">
            <Search className="text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2" />
            <Input
              placeholder="Search tasks..."
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              className="h-8 w-64 pl-9"
            />
          </div>

          {/* Filters */}
          <FiltersDialog
            isOpen={filtersOpen}
            onClose={() => onFiltersOpenChange(false)}
            selectedProject={selectedProject}
            selectedChannel={selectedChannel}
            onProjectChange={onProjectChange}
            onChannelChange={onChannelChange}
            projects={projects}
            channels={channels}
          />
          <Button
            variant="ghost"
            size="sm"
            className="gap-2"
            onClick={() => onFiltersOpenChange(true)}
          >
            <Filter className="h-4 w-4" />
            Filter
          </Button>

          {/* Add Assignee Button */}
          <Dialog
            open={peopleDirectoryOpen}
            onOpenChange={onPeopleDirectoryOpenChange}
          >
            <DialogTrigger asChild>
              <Button variant="ghost" size="sm" className="gap-2">
                <UserPlus className="h-4 w-4" />
                Add Assignee
              </Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-md">
              <DialogHeader />
              <PeopleDirectory
                onSelectUser={() => {
                  onPeopleDirectoryOpenChange(false);
                }}
                showLogo
              />
            </DialogContent>
          </Dialog>
        </div>
      </div>
    </div>
  );
}
