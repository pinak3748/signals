'use client';

import {
  CommandDialog,
  CommandGroup,
  CommandList,
  CommandSeparator,
} from '@/components/ui/command';
import { Kbd } from '@/components/ui/kbd';

interface Shortcut {
  key: string;
  description: string;
  category: string;
}

const shortcuts: Shortcut[] = [
  // Navigation
  { key: '← or j', description: 'Previous task', category: 'Navigation' },
  { key: '→ or k', description: 'Next task', category: 'Navigation' },
  {
    key: 'Space + T',
    description: 'Toggle layout mode',
    category: 'Navigation',
  },

  // Actions
  { key: 'D', description: 'Mark as done', category: 'Actions' },
  { key: 'I', description: 'Ignore task', category: 'Actions' },
  { key: 'O', description: 'Open original message', category: 'Actions' },
  { key: 'A', description: 'Add to to-do', category: 'Actions' },
  { key: 'C', description: 'Copy draft reply', category: 'Actions' },
  { key: 'S', description: 'Send draft reply', category: 'Actions' },

  // General
  { key: 'H', description: 'Show shortcuts', category: 'General' },
];

export function ShortcutsMenu({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const groupedShortcuts = shortcuts.reduce(
    (acc, shortcut) => {
      if (!acc[shortcut.category]) {
        acc[shortcut.category] = [];
      }
      acc[shortcut.category].push(shortcut);
      return acc;
    },
    {} as Record<string, Shortcut[]>
  );

  return (
    <CommandDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Keyboard Shortcuts"
      description="All available keyboard shortcuts"
    >
      <CommandList>
        {Object.entries(groupedShortcuts).map(([category, items], index) => (
          <div key={category}>
            {index > 0 && <CommandSeparator />}
            <CommandGroup heading={category}>
              {items.map((shortcut) => (
                <div
                  key={shortcut.key}
                  className="hover:bg-accent flex items-center justify-between rounded-sm px-2 py-2"
                >
                  <span className="flex-1 text-sm">{shortcut.description}</span>
                  <div className="flex items-center gap-1">
                    {shortcut.key.split(' or ').map((key, idx) => (
                      <span key={idx} className="flex items-center gap-1">
                        {key.split(' + ').map((k, i) => (
                          <span key={i} className="flex items-center gap-1">
                            {i > 0 && (
                              <span className="text-muted-foreground text-xs">
                                +
                              </span>
                            )}
                            <Kbd>{k}</Kbd>
                          </span>
                        ))}
                        {idx < shortcut.key.split(' or ').length - 1 && (
                          <span className="text-muted-foreground mx-1 text-xs">
                            or
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </CommandGroup>
          </div>
        ))}
      </CommandList>
    </CommandDialog>
  );
}
