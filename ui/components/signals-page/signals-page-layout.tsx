'use client';

import { useState } from 'react';
import { ShortcutsMenu } from '@/components/shortcuts-menu';
import { FocusedTaskView, TaskList } from '@/components/signals';
import { useAppStore } from '@/lib/stores/use-app-store';
import { DefaultViewHeader } from './default-view-header';
import { FocusedViewHeader } from './focused-view-header';
import { useKeyboardShortcuts } from './use-keyboard-shortcuts';

export function SignalsPageLayout() {
  const layoutMode = useAppStore((state) => state.layoutMode);
  const toggleLayoutMode = useAppStore((state) => state.toggleLayoutMode);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useKeyboardShortcuts({
    onToggleLayout: toggleLayoutMode,
    onOpenShortcuts: () => setShortcutsOpen(true),
  });

  return (
    <div className="relative">
      {layoutMode === 'default' && (
        <DefaultViewHeader onToggleLayout={toggleLayoutMode} />
      )}

      {layoutMode === 'default' ? (
        <TaskList />
      ) : (
        <div className="relative">
          <FocusedViewHeader onToggleLayout={toggleLayoutMode} />
          <FocusedTaskView />
        </div>
      )}

      {/* Global Shortcuts Menu */}
      <ShortcutsMenu open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
    </div>
  );
}
