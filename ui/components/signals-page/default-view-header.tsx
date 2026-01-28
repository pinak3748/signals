'use client';

import { Filter, LayoutGrid } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface DefaultViewHeaderProps {
  onToggleLayout: () => void;
}

export function DefaultViewHeader({ onToggleLayout }: DefaultViewHeaderProps) {
  return (
    <header className="border-border bg-background/95 supports-backdrop-filter:bg-background/60 sticky top-0 z-50 border-b backdrop-blur">
      <div className="flex items-center justify-between px-6 py-3">
        <Button variant="ghost" size="sm" className="gap-2">
          <Filter className="h-4 w-4" />
          Filter
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="gap-2"
          onClick={onToggleLayout}
          title="Toggle Focused View (Space + T)"
        >
          <LayoutGrid className="h-4 w-4" />
          Display
        </Button>
      </div>
    </header>
  );
}
