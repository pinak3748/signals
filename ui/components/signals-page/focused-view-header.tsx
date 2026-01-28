'use client';

import { Focus, LayoutGrid } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface FocusedViewHeaderProps {
  onToggleLayout: () => void;
}

export function FocusedViewHeader({ onToggleLayout }: FocusedViewHeaderProps) {
  return (
    <header className="border-border bg-background/95 supports-backdrop-filter:bg-background/60 sticky top-0 z-50 border-b backdrop-blur">
      <div className="flex items-center justify-between px-6 py-3">
        <div className="flex items-center gap-2">
          <Focus className="text-primary h-4 w-4" />
          <span className="text-sm font-medium">Focused View</span>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="gap-2"
          onClick={onToggleLayout}
          title="Toggle Default View (Space + T)"
        >
          <LayoutGrid className="h-4 w-4" />
          Default View
        </Button>
      </div>
    </header>
  );
}
