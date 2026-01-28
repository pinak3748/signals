'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  ExternalLink,
  Send,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import { renderMarkdown } from '@/components/shared/markdown-render';
import { getSourceIcon } from '@/components/shared/source-icon';
import { ShortcutsMenu } from '@/components/shortcuts-menu';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Kbd } from '@/components/ui/kbd';
import type { Signal } from '@/lib/api/types';
import {
  useSendReply,
  useSignals,
  useUpdateSignalStatus,
} from '@/lib/hooks/use-signals';
import { useAppStore } from '@/lib/stores/use-app-store';
import {
  ACTIONABILITY_ORDER,
  priorityColors,
  sectionColors,
  sectionDots,
} from './constants';
import { mapActionabilityToGroup } from './utils';

interface ExtractedTask {
  title?: string;
  description?: string;
  priority?: string;
}

export function FocusedTaskView() {
  const filters = useAppStore((state) => state.filters);
  const updateStatusMutation = useUpdateSignalStatus();
  const sendReplyMutation = useSendReply();
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [currentIndex, setCurrentIndex] = useState(0);

  // Fetch signals with filters
  const { data, isLoading, error } = useSignals({
    limit: 100,
    sender_type: filters.senderType,
    priority: filters.priority,
    needs_reply: filters.needsReply,
    project_name: filters.projectName,
    tags: filters.tags,
  });

  // Group and sort signals by priority - only memoize this expensive operation
  const groupedSignals = useMemo(() => {
    const signals = data?.signals || [];
    if (signals.length === 0) return {};

    const grouped = signals.reduce(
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

    // Sort groups by priority order
    const sortedGroups: Record<string, Signal[]> = {};
    Object.keys(grouped)
      .sort((a, b) => {
        const orderA = ACTIONABILITY_ORDER[a] ?? 999;
        const orderB = ACTIONABILITY_ORDER[b] ?? 999;
        return orderA - orderB;
      })
      .forEach((key) => {
        sortedGroups[key] = grouped[key];
      });

    return sortedGroups;
  }, [data?.signals]);

  // Flatten all signals in priority order for navigation
  const allSignals = useMemo(() => {
    return Object.values(groupedSignals).flat();
  }, [groupedSignals]);

  // Safely clamp index to valid range (derived value, no state update needed)
  const safeIndex =
    allSignals.length > 0
      ? Math.min(Math.max(0, currentIndex), allSignals.length - 1)
      : 0;
  const currentSignal = allSignals[safeIndex] || null;

  // Derive current section and related data
  const currentSection = currentSignal
    ? mapActionabilityToGroup(currentSignal.actionability)
    : null;
  const sectionSignals = currentSection
    ? groupedSignals[currentSection] || []
    : [];
  const sectionIndex = currentSignal
    ? sectionSignals.findIndex((s) => s.signal_id === currentSignal.signal_id)
    : -1;

  // Clean draft reply text (simple string operation, no need for useMemo)
  const cleanedDraftReply = currentSignal?.draft_reply
    ? currentSignal.draft_reply.replace(/```/g, '').trim()
    : null;

  // Navigation functions (simple inline functions, no useCallback needed)
  const goToPrevious = () => {
    if (currentIndex > 0) {
      setCurrentIndex(currentIndex - 1);
    }
  };

  const goToNext = () => {
    if (currentIndex < allSignals.length - 1) {
      setCurrentIndex(currentIndex + 1);
    }
  };

  // Action handlers (async operations, keep as regular functions)
  const handleStatusUpdate = async (
    signalId: string,
    status: 'done' | 'ignored' | 'to_do',
    autoAdvance: boolean = true
  ) => {
    try {
      const response = await updateStatusMutation.mutateAsync({
        signalId,
        status,
      });

      // Show appropriate message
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

      // Auto-advance to next signal
      if (autoAdvance) {
        setTimeout(() => {
          setCurrentIndex((prev) => {
            // If we're at the end and there's more than one signal, go back one
            if (prev >= allSignals.length - 1 && prev > 0) {
              return prev - 1;
            }
            return prev;
          });
        }, 100);
      }
    } catch (err) {
      toast.error(
        `Failed to update signal: ${err instanceof Error ? err.message : 'Unknown error'}`
      );
    }
  };

  const handleCopyDraftReply = async () => {
    if (!cleanedDraftReply) return;

    try {
      await navigator.clipboard.writeText(cleanedDraftReply);
      toast.success('Draft reply copied to clipboard');
    } catch {
      toast.error('Failed to copy draft reply');
    }
  };

  const handleSendReply = async () => {
    if (!currentSignal) return;

    if (currentSignal.source_type !== 'slack') {
      toast.error('Reply is only supported for Slack messages');
      return;
    }

    if (!currentSignal.draft_reply) {
      toast.error('No draft reply available');
      return;
    }

    try {
      await sendReplyMutation.mutateAsync({
        signalId: currentSignal.signal_id,
        useDraftReply: true,
      });
      toast.success('Reply sent successfully!');
    } catch (err) {
      toast.error(
        `Failed to send reply: ${err instanceof Error ? err.message : 'Unknown error'}`
      );
    }
  };

  const handleOpenOriginal = () => {
    if (currentSignal?.slack_message_link) {
      window.open(currentSignal.slack_message_link, '_blank');
    } else if (currentSignal?.email_message_link) {
      window.open(currentSignal.email_message_link, '_blank');
    }
  };

  // Keyboard shortcuts - only needed useEffect
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't handle shortcuts if typing in input/textarea
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        return;
      }

      switch (e.key.toLowerCase()) {
        case 'arrowleft':
        case 'j':
          e.preventDefault();
          goToPrevious();
          break;
        case 'arrowright':
        case 'k':
          e.preventDefault();
          goToNext();
          break;
        case 'd':
          e.preventDefault();
          if (currentSignal) {
            handleStatusUpdate(currentSignal.signal_id, 'done');
          }
          break;
        case 'i':
          e.preventDefault();
          if (currentSignal) {
            handleStatusUpdate(currentSignal.signal_id, 'ignored');
          }
          break;
        case 'o':
          e.preventDefault();
          handleOpenOriginal();
          break;
        case 'a':
          e.preventDefault();
          if (currentSignal) {
            handleStatusUpdate(currentSignal.signal_id, 'to_do', false);
          }
          break;
        case 'c':
          e.preventDefault();
          handleCopyDraftReply();
          break;
        case 's':
          e.preventDefault();
          handleSendReply();
          break;
        case 'h':
          e.preventDefault();
          setShortcutsOpen(true);
          break;
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }); // No dependencies - we want fresh closures for all handlers

  // Loading state
  if (isLoading) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-muted-foreground">Loading signals...</div>
      </div>
    );
  }

  // Error state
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

  // Empty state
  if (allSignals.length === 0) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="space-y-2 text-center">
          <div className="text-muted-foreground text-lg">No signals found</div>
          <div className="text-muted-foreground text-sm">
            Try adjusting your filters
          </div>
        </div>
      </div>
    );
  }

  // No signal selected (shouldn't happen with safe index, but keep for safety)
  if (!currentSignal) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-muted-foreground">No signal selected</div>
      </div>
    );
  }

  return (
    <>
      <div className="bg-background relative z-50 flex h-[calc(100vh-55px)] flex-col overflow-hidden">
        {/* Section Header with Navigation */}
        <div
          className={`shrink-0 border-b ${sectionColors[currentSection || ''] || 'bg-muted/50'} supports-backdrop-filter:bg-background/60 backdrop-blur`}
        >
          <div className="flex items-center justify-between px-6 py-3">
            {/* Left: Section Name and Count */}
            <div className="flex items-center gap-3">
              <div
                className={`h-2.5 w-2.5 rounded-full ${sectionDots[currentSection || ''] || 'bg-gray-500'}`}
              />
              <div>
                <h2 className="text-foreground text-sm font-semibold">
                  {currentSection}
                </h2>
                <div className="text-muted-foreground text-xs">
                  {sectionIndex + 1} of {sectionSignals.length} in this section
                </div>
              </div>
            </div>

            {/* Center: Navigation */}
            <div className="flex items-center gap-4">
              <Button
                variant="ghost"
                size="icon"
                onClick={goToPrevious}
                disabled={currentIndex === 0}
                className="h-8 w-8"
                title="Previous (← or j)"
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>

              <div className="text-muted-foreground min-w-[80px] text-center text-sm">
                {safeIndex + 1} of {allSignals.length}
              </div>

              <Button
                variant="ghost"
                size="icon"
                onClick={goToNext}
                disabled={currentIndex >= allSignals.length - 1}
                className="h-8 w-8"
                title="Next (→ or k)"
              >
                <ChevronRight className="h-4 w-4" />
              </Button>
            </div>

            {/* Right: Keyboard Shortcuts Hint */}
            <div className="text-muted-foreground flex items-center gap-2 text-xs">
              <Kbd>←</Kbd>
              <Kbd>→</Kbd>
              <span className="mx-1">or</span>
              <Kbd>j</Kbd>
              <Kbd>k</Kbd>
              <span className="mx-2">•</span>
              <button
                onClick={() => setShortcutsOpen(true)}
                className="hover:text-foreground text-xs underline"
                title="Show all shortcuts (H)"
              >
                <Kbd>H</Kbd> for help
              </button>
            </div>
          </div>
        </div>

        {/* Main Content Area - Single Screen Layout */}
        <div className="grid flex-1 grid-cols-2 gap-4 overflow-hidden px-6 py-4">
          {/* Left: Original Message */}
          <div className="flex flex-col overflow-y-auto">
            <div className="mb-3 flex shrink-0 flex-wrap items-center gap-3">
              {/* Source Icon */}
              <div className="flex items-center gap-2">
                {typeof getSourceIcon(currentSignal.source_type) ===
                'string' ? (
                  <span className="text-base">
                    {getSourceIcon(currentSignal.source_type) as string}
                  </span>
                ) : (
                  getSourceIcon(currentSignal.source_type)
                )}
                <span className="text-muted-foreground text-xs capitalize">
                  {currentSignal.source_type}
                </span>
              </div>

              {/* Priority Badge */}
              <Badge
                variant="secondary"
                className={`text-xs ${priorityColors[currentSignal.priority] || priorityColors.medium}`}
              >
                {currentSignal.priority}
              </Badge>

              {/* Message Type */}
              {currentSignal.message_type && (
                <Badge variant="outline" className="text-xs">
                  {currentSignal.message_type}
                </Badge>
              )}

              {/* Project Name */}
              {currentSignal.project_name && (
                <Badge variant="outline" className="text-xs">
                  {currentSignal.project_name}
                </Badge>
              )}

              {/* Sender Info */}
              <div className="text-muted-foreground text-xs">
                from{' '}
                <span className="text-foreground font-medium">
                  {currentSignal.sender_name}
                </span>
                <span className="ml-1">({currentSignal.sender_type})</span>
              </div>

              {/* Channel Name */}
              {currentSignal.channel_name && (
                <div className="text-muted-foreground text-xs">
                  in{' '}
                  <span className="text-foreground font-medium">
                    #{currentSignal.channel_name}
                  </span>
                </div>
              )}
            </div>

            {/* Message Content */}
            <div className="text-foreground flex-1 text-sm">
              {renderMarkdown(currentSignal.aggregated_text)}
            </div>
          </div>

          {/* Right: Draft Reply (Top) and Tasks (Bottom) */}
          <div className="flex flex-col gap-4 overflow-hidden">
            {/* Draft Reply Section */}
            <div className="flex shrink-0 flex-col">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-muted-foreground text-xs font-semibold uppercase">
                  Draft Reply
                </h3>
                {cleanedDraftReply && (
                  <div className="flex items-center gap-2">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={handleCopyDraftReply}
                      className="h-6 text-xs"
                      title="Copy draft reply (C)"
                    >
                      <Copy className="mr-1 h-3 w-3" />
                      Copy <Kbd className="ml-1">C</Kbd>
                    </Button>
                    {currentSignal.source_type === 'slack' && (
                      <Button
                        onClick={handleSendReply}
                        disabled={sendReplyMutation.isPending}
                        size="sm"
                        className="h-6 text-xs"
                        title="Send reply (S)"
                      >
                        <Send className="mr-1 h-3 w-3" />
                        Send <Kbd className="ml-1">S</Kbd>
                      </Button>
                    )}
                  </div>
                )}
              </div>
              {cleanedDraftReply ? (
                <div className="bg-muted/20 border-border rounded-md border p-3">
                  <div className="text-muted-foreground text-xs whitespace-pre-wrap">
                    {cleanedDraftReply}
                  </div>
                </div>
              ) : (
                <div className="text-muted-foreground bg-muted/20 border-border rounded-md border py-4 text-center text-xs">
                  No draft reply available
                </div>
              )}
            </div>

            {/* Extracted Tasks Section */}
            <div className="flex flex-1 flex-col overflow-y-auto">
              <h3 className="text-muted-foreground mb-3 shrink-0 text-xs font-semibold uppercase">
                Extracted Tasks
              </h3>
              {currentSignal.extracted_tasks &&
              currentSignal.extracted_tasks.length > 0 ? (
                <div className="space-y-2">
                  {currentSignal.extracted_tasks.map(
                    (task: ExtractedTask, idx: number) => (
                      <div
                        key={idx}
                        className="bg-muted/30 border-border rounded-md border p-3"
                      >
                        <div className="mb-1 text-sm font-medium">
                          {task.title || 'Untitled Task'}
                        </div>
                        {task.description && (
                          <div className="text-muted-foreground line-clamp-2 text-xs">
                            {task.description}
                          </div>
                        )}
                      </div>
                    )
                  )}
                </div>
              ) : (
                <div className="text-muted-foreground py-8 text-center text-xs">
                  No tasks extracted
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Action Buttons at Bottom - Always Visible */}
        <div className="bg-card/95 supports-backdrop-filter:bg-card/80 sticky bottom-0 z-10 shrink-0 border-t px-6 py-3 backdrop-blur">
          <div className="flex items-center justify-center gap-2">
            {/* Mark as Done */}
            <Button
              onClick={() =>
                handleStatusUpdate(currentSignal.signal_id, 'done')
              }
              disabled={updateStatusMutation.isPending}
              className="max-w-[200px] flex-1"
              variant="default"
              title="Mark as done (D)"
            >
              <Check className="mr-2 h-4 w-4" />
              Done <Kbd className="ml-2">D</Kbd>
            </Button>

            {/* Ignore */}
            <Button
              onClick={() =>
                handleStatusUpdate(currentSignal.signal_id, 'ignored')
              }
              disabled={updateStatusMutation.isPending}
              variant="outline"
              className="max-w-[200px] flex-1"
              title="Ignore (I)"
            >
              <X className="mr-2 h-4 w-4" />
              Ignore <Kbd className="ml-2">I</Kbd>
            </Button>

            {/* Open Original */}
            {(currentSignal.slack_message_link ||
              currentSignal.email_message_link) && (
              <Button
                onClick={handleOpenOriginal}
                variant="outline"
                className="max-w-[200px] flex-1"
                title="Open original (O)"
              >
                <ExternalLink className="mr-2 h-4 w-4" />
                Open <Kbd className="ml-2">O</Kbd>
              </Button>
            )}

            {/* Add to To-Do */}
            <Button
              onClick={() =>
                handleStatusUpdate(currentSignal.signal_id, 'to_do', false)
              }
              disabled={updateStatusMutation.isPending}
              variant="outline"
              className="max-w-[200px] flex-1"
              title="Add to to-do (A)"
            >
              Add to To-Do <Kbd className="ml-2">A</Kbd>
            </Button>
          </div>
        </div>
      </div>

      {/* Shortcuts Menu */}
      <ShortcutsMenu open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
    </>
  );
}
