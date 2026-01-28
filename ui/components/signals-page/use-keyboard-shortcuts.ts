import { useEffect } from 'react';

interface UseKeyboardShortcutsOptions {
  onToggleLayout: () => void;
  onOpenShortcuts: () => void;
}

export function useKeyboardShortcuts({
  onToggleLayout,
  onOpenShortcuts,
}: UseKeyboardShortcutsOptions) {
  useEffect(() => {
    let spacePressed = false;
    let spaceTimeout: NodeJS.Timeout | null = null;

    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't handle shortcuts if user is typing in an input/textarea
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        spacePressed = false;
        return;
      }

      // Track Space key press
      if (e.key === ' ' || e.code === 'Space') {
        spacePressed = true;
        // Clear space after 500ms if no T follows
        if (spaceTimeout) clearTimeout(spaceTimeout);
        spaceTimeout = setTimeout(() => {
          spacePressed = false;
        }, 500);
        // Prevent default scrolling only if we're going to handle Space+T
        // We'll prevent it when T is pressed
        return;
      }

      // If T is pressed while Space is held
      if ((e.key === 't' || e.key === 'T') && spacePressed) {
        e.preventDefault();
        spacePressed = false;
        if (spaceTimeout) clearTimeout(spaceTimeout);
        onToggleLayout();
      } else if (e.key === 'h' || e.key === 'H') {
        // Shortcuts menu
        e.preventDefault();
        onOpenShortcuts();
      } else if (e.key !== ' ') {
        // Reset if any other key is pressed
        spacePressed = false;
        if (spaceTimeout) clearTimeout(spaceTimeout);
      }
    };

    const handleKeyUp = (e: KeyboardEvent) => {
      if (e.key === ' ' || e.code === 'Space') {
        // Clear space after a short delay
        setTimeout(() => {
          spacePressed = false;
        }, 100);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
      if (spaceTimeout) clearTimeout(spaceTimeout);
    };
  }, [onToggleLayout, onOpenShortcuts]);
}
