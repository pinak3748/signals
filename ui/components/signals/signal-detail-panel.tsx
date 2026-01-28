'use client';

import { getSourceIcon } from '@/components/shared/source-icon';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet';
import type { Signal } from '@/lib/api/types';
import { priorityColors } from './constants';
import { SignalMetadata } from './signal-metadata';
import { SignalTabs } from './signal-tabs';

interface SignalDetailPanelProps {
  signal: Signal | null;
  onClose: () => void;
}

export function SignalDetailPanel({ signal, onClose }: SignalDetailPanelProps) {
  if (!signal) return null;

  return (
    <Sheet open={!!signal} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader className="border-b pb-4">
          <SheetTitle className="text-lg">Signal Details</SheetTitle>
        </SheetHeader>

        <div className="my-4 space-y-4 px-6">
          <SignalMetadata
            signal={signal}
            priorityColors={priorityColors}
            sourceIcon={getSourceIcon(signal.source_type)}
            sourceType={signal.source_type}
          />

          {/* Tabs for Messages and Tasks */}
          <SignalTabs signal={signal} />
        </div>
      </SheetContent>
    </Sheet>
  );
}
