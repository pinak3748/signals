'use client';

import { useState } from 'react';
import { Check, ExternalLink, Reply, X } from 'lucide-react';
import { toast } from 'sonner';
import { getSourceIcon } from '@/components/shared/source-icon';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Signal } from '@/lib/api/types';
import { useSignals, useUpdateSignalStatus } from '@/lib/hooks/use-signals';
import { useAppStore } from '@/lib/stores/use-app-store';
import { priorityColors } from './constants';
import { SignalDetailPanel } from './signal-detail-panel';
import { getSignalTitle, mapActionabilityToGroup } from './utils';

export function TaskList() {
  const filters = useAppStore((state) => state.filters);
  const [selectedSignal, setSelectedSignal] = useState<Signal | null>(null);
  const updateStatusMutation = useUpdateSignalStatus();

  // Fetch signals with filters (already filters out done/ignored)
  const { data, isLoading, error } = useSignals({
    limit: 100,
    sender_type: filters.senderType,
    priority: filters.priority,
    needs_reply: filters.needsReply,
    project_name: filters.projectName,
    tags: filters.tags,
  });

  const handleStatusUpdate = async (
    signalId: string,
    status: 'done' | 'ignored' | 'to_do'
  ) => {
    try {
      const response = await updateStatusMutation.mutateAsync({
        signalId,
        status,
      });

      // Show appropriate message based on status and task creation
      if (
        status === 'to_do' &&
        response.task_count &&
        response.task_count > 1
      ) {
        toast.success(`${response.task_count} tasks created`);
      } else if (status === 'to_do') {
        toast.success('Task created');
      } else {
        toast.success(`Signal marked as ${status}`);
      }

      // Close detail panel if open
      if (selectedSignal?.signal_id === signalId) {
        setSelectedSignal(null);
      }
    } catch (error) {
      toast.error(
        `Failed to update signal status: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  if (isLoading) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-muted-foreground">Loading signals...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-destructive">
          Error loading signals:{' '}
          {error instanceof Error ? error.message : 'Unknown error'}
        </div>
      </div>
    );
  }

  const signals = data?.signals || [];

  // Group signals by actionability
  const groupedTasks = signals.reduce(
    (acc, signal) => {
      const group = mapActionabilityToGroup(signal.actionability);
      if (!acc[group]) {
        acc[group] = [];
      }
      acc[group].push(signal);
      return acc;
    },
    {} as Record<string, Signal[]>
  );

  // If no signals, show empty state
  if (signals.length === 0) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-muted-foreground">No signals found</div>
      </div>
    );
  }

  return (
    <div className="bg-background relative min-h-screen">
      {/* Task Groups */}
      <div className="">
        {Object.entries(groupedTasks).map(([actionability, groupSignals]) => (
          <div key={actionability} className="mb-2">
            <div className="sticky top-[55px] z-40 flex items-center justify-between bg-gray-50 py-2.5">
              <div className="flex items-center gap-2 px-4">
                <div
                  className={`h-2 w-2 rounded-full ${
                    actionability === 'Action Needed'
                      ? 'bg-yellow-500'
                      : actionability === 'Reply Needed'
                        ? 'bg-green-500'
                        : actionability === 'Action and Reply Needed'
                          ? 'bg-orange-500'
                          : actionability === 'No Action Needed'
                            ? 'bg-blue-500'
                            : 'bg-gray-500'
                  }`}
                />
                <h2 className="text-foreground text-sm font-medium">
                  {actionability}
                </h2>
                <span className="text-muted-foreground text-sm">
                  {groupSignals.length}
                </span>
              </div>
            </div>
            {/* Task Items */}
            <div className="mt-2 space-y-1">
              {groupSignals.map((signal) => (
                <div
                  key={signal.signal_id}
                  className="group hover:bg-accent/50 flex items-center gap-3 rounded-md px-4 py-2 transition-colors"
                >
                  {/* Title - Better title when multiple tasks */}
                  <div
                    className="min-w-0 flex-1 cursor-pointer"
                    onClick={() => setSelectedSignal(signal)}
                  >
                    <span className="text-foreground text-sm">
                      {getSignalTitle(signal)}
                    </span>
                  </div>

                  {/* Right Side Info */}
                  <div className="flex shrink-0 items-center gap-2">
                    {/* Links Icon - Show if links exist */}
                    {signal.links && signal.links.length > 0 && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="h-7 w-7 text-green-600 hover:bg-green-50 hover:text-green-700"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedSignal(signal);
                        }}
                        title={`${signal.links.length} link${signal.links.length > 1 ? 's' : ''} extracted`}
                      >
                        <ExternalLink className="h-4 w-4" />
                      </Button>
                    )}

                    {/* File Icon - Show if file attachments exist */}
                    {signal.is_file && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="h-7 w-7 text-amber-600 hover:bg-amber-50 hover:text-amber-700"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedSignal(signal);
                        }}
                        title="Contains file attachments"
                      >
                        <span className="text-xs">📎</span>
                      </Button>
                    )}

                    {/* Reply Icon - Show if draft_reply exists */}
                    {signal.draft_reply && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="h-7 w-7 text-blue-600 hover:bg-blue-50 hover:text-blue-700"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedSignal(signal);
                        }}
                        title="View draft reply"
                      >
                        <Reply className="h-4 w-4" />
                      </Button>
                    )}

                    {/* Action Buttons */}
                    <div className="flex items-center gap-1">
                      {/* Tick Button - Mark as done */}
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="h-7 w-7 text-green-600 hover:bg-green-50 hover:text-green-700"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleStatusUpdate(signal.signal_id, 'done');
                        }}
                        disabled={updateStatusMutation.isPending}
                        title="Mark as done"
                      >
                        <Check className="h-4 w-4" />
                      </Button>

                      {/* Ignore Button */}
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        className="h-7 w-7 text-gray-600 hover:bg-gray-50 hover:text-gray-700"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleStatusUpdate(signal.signal_id, 'ignored');
                        }}
                        disabled={updateStatusMutation.isPending}
                        title="Ignore"
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>

                    {/* Source Icon */}
                    <div className="flex shrink-0 items-center text-base">
                      {typeof getSourceIcon(signal.source_type) === 'string' ? (
                        <span>
                          {getSourceIcon(signal.source_type) as string}
                        </span>
                      ) : (
                        getSourceIcon(signal.source_type)
                      )}
                    </div>

                    {/* Priority Badge */}
                    <Badge
                      variant="secondary"
                      className={`text-xs ${priorityColors[signal.priority]}`}
                    >
                      {signal.priority}
                    </Badge>

                    {/* Message Type Badge */}
                    {signal.message_type && (
                      <Badge variant="outline" className="h-5 px-2 text-xs">
                        {signal.message_type}
                      </Badge>
                    )}

                    {/* Project Name */}
                    {signal.project_name && (
                      <div className="text-muted-foreground flex items-center gap-1.5 text-xs">
                        <svg
                          className="h-3.5 w-3.5"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          viewBox="0 0 24 24"
                        >
                          <path d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
                        </svg>
                        <span>{signal.project_name}</span>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Side Panel for Signal Details */}
      <SignalDetailPanel
        signal={selectedSignal}
        onClose={() => setSelectedSignal(null)}
      />
    </div>
  );
}
