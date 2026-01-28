import type { Actionability, Signal, Task } from '@/lib/api/types';

/**
 * Maps signal actionability to display group name
 */
export function mapActionabilityToGroup(
  actionability: Actionability | null | undefined
): string {
  if (!actionability) return 'Action Needed';

  switch (actionability) {
    case 'action':
      return 'Action Needed';
    case 'reply':
      return 'Reply Needed';
    case 'both':
      return 'Action and Reply Needed';
    case 'none':
      return 'No Action Needed';
    default:
      return 'Action Needed';
  }
}

/**
 * Generates a better title for signals based on extracted tasks
 */
export function getSignalTitle(signal: Signal): string {
  // If we have multiple tasks, create a summary title
  if (signal.extracted_tasks && signal.extracted_tasks.length > 1) {
    const taskCount = signal.extracted_tasks.length;
    // Get the first few task titles
    const taskTitles = signal.extracted_tasks
      .slice(0, 3)
      .map((task: Task) => task.title || '')
      .filter(Boolean);

    if (taskCount <= 3) {
      // If 3 or fewer tasks, list them
      return `${taskCount} tasks: ${taskTitles.join(', ')}`;
    } else {
      // If more than 3, show first few and count
      return `${taskCount} tasks: ${taskTitles.join(', ')}...`;
    }
  } else if (signal.extracted_tasks && signal.extracted_tasks.length === 1) {
    // Single task - use its title
    const taskTitle = signal.extracted_tasks[0].title;
    if (taskTitle) {
      return taskTitle;
    }
  }

  // Fallback: truncate aggregated text
  const maxLength = 100;
  if (signal.aggregated_text.length <= maxLength) {
    return signal.aggregated_text;
  }
  return signal.aggregated_text.slice(0, maxLength) + '...';
}
