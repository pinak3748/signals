import React from 'react';
import Image from 'next/image';
import { MessageSquare } from 'lucide-react';

export function getSourceIcon(sourceType: string): string | React.ReactNode {
  switch (sourceType.toLowerCase()) {
    case 'slack':
      return <Image src="/slack.svg" alt="Slack" width={14} height={14} />;
    case 'email':
      return <Image src="/email.svg" alt="Email" width={14} height={14} />;
    case 'whatsapp':
      return '💬';
    case 'call':
      return '📞';
    default:
      return <MessageSquare className="h-4 w-4" />;
  }
}
