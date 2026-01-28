'use client';

import { useState } from 'react';
import { Check, Copy, ExternalLink, Plus, Send } from 'lucide-react';
import { toast } from 'sonner';
import { renderMarkdown } from '@/components/shared/markdown-render';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import type { Signal, Task } from '@/lib/api/types';
import { useSendReply, useUpdateSignalStatus } from '@/lib/hooks/use-signals';
import { priorityOrder } from './constants';
import { TaskCard } from './task-card';

interface SignalTabsProps {
  signal: Signal;
}

function sortTasksByPriority(tasks: Task[]): Task[] {
  return [...tasks].sort((a, b) => {
    const priorityA = a.priority || 'medium';
    const priorityB = b.priority || 'medium';
    return priorityOrder[priorityA] - priorityOrder[priorityB];
  });
}

export function SignalTabs({ signal }: SignalTabsProps) {
  const hasTasks = signal.extracted_tasks && signal.extracted_tasks.length > 0;
  const sortedTasks = hasTasks
    ? sortTasksByPriority(signal.extracted_tasks!)
    : [];
  const updateStatusMutation = useUpdateSignalStatus();
  const sendReplyMutation = useSendReply();
  const [copied, setCopied] = useState(false);
  const [showCustomReply, setShowCustomReply] = useState(false);
  const [customReplyText, setCustomReplyText] = useState('');

  const handleAddToTodo = async () => {
    try {
      const response = await updateStatusMutation.mutateAsync({
        signalId: signal.signal_id,
        status: 'to_do',
      });

      // Show appropriate message based on number of tasks created
      if (response.task_count && response.task_count > 1) {
        toast.success(
          `${response.task_count} tasks created and added to to-do`
        );
      } else {
        toast.success('Task created and added to to-do');
      }
    } catch (error) {
      toast.error(
        `Failed to create task: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  const handleCopyDraftReply = async () => {
    if (signal.draft_reply) {
      try {
        await navigator.clipboard.writeText(signal.draft_reply);
        setCopied(true);
        toast.success('Draft reply copied to clipboard');
        setTimeout(() => setCopied(false), 2000);
      } catch (error: unknown) {
        toast.error(
          `Failed to copy draft reply: ${error instanceof Error ? error.message : 'Unknown error'}`
        );
      }
    }
  };

  const handleSendReply = async (useDraft: boolean = true) => {
    try {
      const replyText = useDraft ? undefined : customReplyText.trim();

      if (!useDraft && !replyText) {
        toast.error('Please enter a reply message');
        return;
      }

      // Check if signal is from Slack
      if (signal.source_type !== 'slack') {
        toast.error('Reply is only supported for Slack messages');
        return;
      }

      await sendReplyMutation.mutateAsync({
        signalId: signal.signal_id,
        replyText,
        useDraftReply: useDraft,
      });

      toast.success('Reply sent successfully!');
      setShowCustomReply(false);
      setCustomReplyText('');
    } catch (error) {
      toast.error(
        `Failed to send reply: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  return (
    <Tabs defaultValue={hasTasks ? 'tasks' : 'messages'} className="w-full">
      <TabsList className="grid w-full grid-cols-2">
        <TabsTrigger value="messages">Messages</TabsTrigger>
        <TabsTrigger value="tasks" disabled={!hasTasks}>
          Tasks {hasTasks && `(${signal.extracted_tasks?.length})`}
        </TabsTrigger>
      </TabsList>

      <TabsContent value="messages" className="mt-4 space-y-4">
        <div className="bg-muted/30 rounded-lg border p-4">
          {renderMarkdown(signal.aggregated_text)}
        </div>

        {/* Extracted Links Section */}
        {signal.links && signal.links.length > 0 && (
          <div className="rounded-lg border border-green-200 bg-green-50 p-4 dark:border-green-800 dark:bg-green-950/20">
            <h4 className="mb-2 text-sm font-medium text-green-900 dark:text-green-100">
              Extracted Links ({signal.links.length})
            </h4>
            <div className="space-y-1.5">
              {signal.links.map((link, index) => (
                <a
                  key={index}
                  href={link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-2 text-sm break-all text-green-800 hover:text-green-900 hover:underline dark:text-green-200 dark:hover:text-green-100"
                >
                  <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{link}</span>
                </a>
              ))}
            </div>
          </div>
        )}

        {/* File Indicator */}
        {signal.is_file && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-800 dark:bg-amber-950/20">
            <div className="flex items-center gap-2 text-sm text-amber-800 dark:text-amber-200">
              <span>📎</span>
              <span>This message contains file attachments</span>
            </div>
          </div>
        )}

        {/* Draft Reply Section */}
        {signal.draft_reply && (
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-800 dark:bg-blue-950/20">
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-sm font-medium text-blue-900 dark:text-blue-100">
                Draft Reply
              </h4>
              <div className="flex items-center gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={handleCopyDraftReply}
                  className="h-7"
                >
                  {copied ? (
                    <>
                      <Check className="mr-1 h-3.5 w-3.5" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="mr-1 h-3.5 w-3.5" />
                      Copy
                    </>
                  )}
                </Button>
                {signal.source_type === 'slack' && (
                  <Button
                    variant="default"
                    size="sm"
                    onClick={() => handleSendReply(true)}
                    disabled={sendReplyMutation.isPending}
                    className="h-7 bg-green-600 hover:bg-green-700"
                  >
                    {sendReplyMutation.isPending ? (
                      <>
                        <span className="mr-1 animate-spin">⏳</span>
                        Sending...
                      </>
                    ) : (
                      <>
                        <Send className="mr-1 h-3.5 w-3.5" />
                        Send Reply
                      </>
                    )}
                  </Button>
                )}
              </div>
            </div>
            <div className="text-sm whitespace-pre-wrap text-blue-800 dark:text-blue-200">
              {signal.draft_reply}
            </div>
          </div>
        )}

        {/* Custom Reply Section */}
        {signal.source_type === 'slack' && (
          <div className="rounded-lg border border-purple-200 bg-purple-50 p-4 dark:border-purple-800 dark:bg-purple-950/20">
            {!showCustomReply ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowCustomReply(true)}
                className="w-full"
              >
                <Send className="mr-2 h-4 w-4" />
                Send Custom Reply
              </Button>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-medium text-purple-900 dark:text-purple-100">
                    Custom Reply
                  </h4>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setShowCustomReply(false);
                      setCustomReplyText('');
                    }}
                    className="h-7"
                  >
                    Cancel
                  </Button>
                </div>
                <Textarea
                  value={customReplyText}
                  onChange={(e) => setCustomReplyText(e.target.value)}
                  placeholder="Type your reply here..."
                  className="min-h-[80px] text-sm"
                  disabled={sendReplyMutation.isPending}
                />
                <div className="flex gap-2">
                  <Button
                    variant="default"
                    size="sm"
                    onClick={() => handleSendReply(false)}
                    disabled={
                      sendReplyMutation.isPending || !customReplyText.trim()
                    }
                    className="flex-1 bg-green-600 hover:bg-green-700"
                  >
                    {sendReplyMutation.isPending ? (
                      <>
                        <span className="mr-1 animate-spin">⏳</span>
                        Sending...
                      </>
                    ) : (
                      <>
                        <Send className="mr-1 h-3.5 w-3.5" />
                        Send
                      </>
                    )}
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Add to To-Do Button */}
        <Button
          onClick={handleAddToTodo}
          disabled={updateStatusMutation.isPending}
          className="w-full"
          variant="outline"
        >
          <Plus className="mr-2 h-4 w-4" />
          {updateStatusMutation.isPending ? 'Creating task...' : 'Add to To-Do'}
        </Button>
      </TabsContent>

      <TabsContent value="tasks" className="mt-4">
        {hasTasks ? (
          <div className="space-y-2">
            {sortedTasks.map((task, idx) => (
              <TaskCard key={idx} task={task} />
            ))}
          </div>
        ) : (
          <div className="text-muted-foreground py-8 text-center text-sm">
            No tasks extracted
          </div>
        )}
      </TabsContent>
    </Tabs>
  );
}
