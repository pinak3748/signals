'use client';

import React from 'react';
import { ExternalLink } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import type { Signal } from '@/lib/api/types';

interface SignalMetadataProps {
  signal: Signal;
  priorityColors: Record<string, string>;
  sourceIcon: string | React.ReactNode;
  sourceType: string;
}

export function SignalMetadata({
  signal,
  priorityColors,
  sourceIcon,
  sourceType,
}: SignalMetadataProps) {
  return (
    <div className="grid grid-cols-1 flex-wrap gap-3 text-sm md:grid-cols-3">
      {/* Platform */}
      <div>
        <div className="text-muted-foreground mb-1 text-xs">Platform</div>
        <div className="flex items-center gap-1.5">
          <span className="flex items-center text-base">
            {typeof sourceIcon === 'string' ? (
              <span>{sourceIcon}</span>
            ) : (
              sourceIcon
            )}
          </span>
          <span className="text-xs font-medium capitalize">{sourceType}</span>
        </div>
      </div>

      {/* Priority */}
      <div>
        <div className="text-muted-foreground mb-1 text-xs">Priority</div>
        <Badge
          variant="secondary"
          className={`text-xs ${priorityColors[signal.priority]}`}
        >
          {signal.priority}
        </Badge>
      </div>

      {/* Message Type */}
      {signal.message_type && (
        <div>
          <div className="text-muted-foreground mb-1 text-xs">Type</div>
          <Badge variant="outline" className="text-xs">
            {signal.message_type}
          </Badge>
        </div>
      )}

      {/* Actionability */}
      {signal.actionability && (
        <div>
          <div className="text-muted-foreground mb-1 text-xs">
            Actionability
          </div>
          <Badge variant="outline" className="text-xs">
            {signal.actionability}
          </Badge>
        </div>
      )}

      {/* Project */}
      {signal.project_name && (
        <div>
          <div className="text-muted-foreground mb-1 text-xs">Project</div>
          <div className="text-xs font-medium">{signal.project_name}</div>
        </div>
      )}

      {/* Sender */}
      <div>
        <div className="text-muted-foreground mb-1 text-xs">Sender</div>
        <div className="text-xs font-medium">
          {signal.sender_name}
          <span className="text-muted-foreground ml-1">
            ({signal.sender_type})
          </span>
        </div>
      </div>

      {/* Sentiment */}
      {signal.sentiment && (
        <div>
          <div className="text-muted-foreground mb-1 text-xs">Sentiment</div>
          <div className="text-xs font-medium">{signal.sentiment}</div>
        </div>
      )}

      {/* Needs Reply */}
      {signal.needs_reply && (
        <div className="md:col-span-3">
          <Badge variant="destructive" className="text-xs">
            Needs Reply
          </Badge>
        </div>
      )}

      {/* Tags */}
      {signal.tags && signal.tags.length > 0 && (
        <div className="md:col-span-3">
          <div className="text-muted-foreground mb-1 text-xs">Tags</div>
          <div className="flex flex-wrap gap-1">
            {signal.tags.map((tag) => (
              <Badge key={tag} variant="outline" className="text-xs">
                {tag}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {/* Slack Link */}
      {signal.slack_message_link && (
        <div className="md:col-span-3">
          <a
            href={signal.slack_message_link}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs text-blue-600 underline hover:text-blue-700"
          >
            <ExternalLink className="h-3 w-3" />
            Open on Slack
          </a>
        </div>
      )}

      {/* Email Link */}
      {signal.email_message_link && (
        <div className="md:col-span-3">
          <a
            href={signal.email_message_link}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs text-blue-600 underline hover:text-blue-700"
          >
            <ExternalLink className="h-3 w-3" />
            Open in Gmail
          </a>
        </div>
      )}

      {/* Extracted Links */}
      {signal.links && signal.links.length > 0 && (
        <div className="md:col-span-3">
          <div className="text-muted-foreground mb-2 text-xs">
            Links ({signal.links.length})
          </div>
          <div className="flex flex-col gap-1.5">
            {signal.links.map((link, index) => (
              <a
                key={index}
                href={link}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-xs break-all text-blue-600 underline hover:text-blue-700"
              >
                <ExternalLink className="h-3 w-3 shrink-0" />
                <span className="truncate">{link}</span>
              </a>
            ))}
          </div>
        </div>
      )}

      {/* File Indicator */}
      {signal.is_file && (
        <div className="md:col-span-3">
          <Badge variant="outline" className="text-xs">
            📎 Contains attachments
          </Badge>
        </div>
      )}
    </div>
  );
}
