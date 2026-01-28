'use client';

import { useMemo, useState } from 'react';
import {
  closestCorners,
  DndContext,
  DragEndEvent,
  DragOverlay,
  DragStartEvent,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import { toast } from 'sonner';
import type { Task, TaskStatus, User } from '@/lib/api/types';
import { useChannels } from '@/lib/hooks/use-channels';
import {
  useCreateTask,
  useDeleteTask,
  useTasks,
  useUpdateTask,
} from '@/lib/hooks/use-tasks';
import { useUsers } from '@/lib/hooks/use-users';
import { AssignTaskDialog } from './assign-task-dialog';
import { COLUMNS } from './constants';
import { DeleteTaskDialog } from './delete-task-dialog';
import { KanbanColumn } from './kanban-column';
import { KanbanHeader } from './kanban-header';
import { TaskCard } from './task-card';
import { TaskDetailDialog } from './task-detail-dialog';

export function KanbanBoard() {
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedProject, setSelectedProject] = useState<string | null>(null);
  const [selectedChannel, setSelectedChannel] = useState<string | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [peopleDirectoryOpen, setPeopleDirectoryOpen] = useState(false);
  const [selectedTaskForAssignment, setSelectedTaskForAssignment] =
    useState<Task | null>(null);
  const [selectedTaskForDetail, setSelectedTaskForDetail] =
    useState<Task | null>(null);
  const [deleteTaskId, setDeleteTaskId] = useState<string | null>(null);
  const [activeTask, setActiveTask] = useState<Task | null>(null);

  // Fetch tasks
  const {
    data: tasksData,
    isLoading,
    error,
  } = useTasks({
    limit: 1000,
    project_name: selectedProject || undefined,
    channel_name: selectedChannel || undefined,
  });

  // Fetch users and channels
  const { data: usersData } = useUsers();
  const { data: channelsData } = useChannels();

  const updateTaskMutation = useUpdateTask();
  const createTaskMutation = useCreateTask();
  const deleteTaskMutation = useDeleteTask();

  // Drag and drop sensors
  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 8,
      },
    })
  );

  // Get unique projects from tasks
  const projects = useMemo(() => {
    if (!tasksData?.tasks) return [];
    const projectSet = new Set<string>();
    tasksData.tasks.forEach((task) => {
      if (task.project_name) {
        projectSet.add(task.project_name);
      }
    });
    return Array.from(projectSet).sort();
  }, [tasksData]);

  // Filter and group tasks
  const groupedTasks = useMemo(() => {
    if (!tasksData?.tasks) return { backlog: [], in_progress: [], done: [] };

    let filtered = tasksData.tasks;

    // Apply search filter
    if (searchQuery.trim()) {
      const query = searchQuery.toLowerCase();
      filtered = filtered.filter(
        (task) =>
          task.title.toLowerCase().includes(query) ||
          task.description?.toLowerCase().includes(query)
      );
    }

    // Group by status
    const grouped: Record<TaskStatus, Task[]> = {
      backlog: [],
      in_progress: [],
      done: [],
    };

    filtered.forEach((task) => {
      if (task.status in grouped) {
        grouped[task.status as TaskStatus].push(task);
      } else {
        grouped.backlog.push(task);
      }
    });

    return grouped;
  }, [tasksData, searchQuery]);

  const handleDragStart = (event: DragStartEvent) => {
    const { active } = event;
    const task = tasksData?.tasks.find((t) => t.task_id === active.id);
    setActiveTask(task || null);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveTask(null);

    if (!over) return;

    const taskId = active.id as string;
    const newStatus = over.id as TaskStatus;

    // Check if dropping on a column
    const isValidColumn = COLUMNS.some((col) => col.id === newStatus);
    if (!isValidColumn) return;

    // Don't update if status hasn't changed
    const currentTask = tasksData?.tasks.find((t) => t.task_id === taskId);
    if (currentTask?.status === newStatus) return;

    try {
      await updateTaskMutation.mutateAsync({
        taskId,
        updates: { status: newStatus },
      });
      toast.success('Task moved');
    } catch (error) {
      toast.error(
        `Failed to move task: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  const handleAssignTask = async (taskId: string, user: User) => {
    try {
      await updateTaskMutation.mutateAsync({
        taskId,
        updates: {
          assignee_id: user.id,
          assignee_name: user.display_name || user.real_name || user.name,
        },
      });
      toast.success(
        `Task assigned to ${user.display_name || user.real_name || user.name}`
      );
      setSelectedTaskForAssignment(null);
      setPeopleDirectoryOpen(false);
    } catch (error) {
      toast.error(
        `Failed to assign task: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  const handleDeleteTask = async () => {
    if (!deleteTaskId) return;
    try {
      await deleteTaskMutation.mutateAsync(deleteTaskId);
      toast.success('Task deleted');
      setDeleteTaskId(null);
    } catch (error) {
      toast.error(
        `Failed to delete task: ${error instanceof Error ? error.message : 'Unknown error'}`
      );
    }
  };

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map((n) => n[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  if (isLoading) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-muted-foreground">Loading tasks...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-background flex min-h-screen items-center justify-center">
        <div className="text-destructive">
          Error loading tasks:{' '}
          {error instanceof Error ? error.message : 'Unknown error'}
        </div>
      </div>
    );
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCorners}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
    >
      <div className="min-h-screen bg-white">
        {/* Header */}
        <KanbanHeader
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          users={usersData?.users || []}
          getInitials={getInitials}
          filtersOpen={filtersOpen}
          onFiltersOpenChange={setFiltersOpen}
          peopleDirectoryOpen={
            peopleDirectoryOpen && !selectedTaskForAssignment
          }
          onPeopleDirectoryOpenChange={setPeopleDirectoryOpen}
          selectedProject={selectedProject}
          selectedChannel={selectedChannel}
          onProjectChange={setSelectedProject}
          onChannelChange={setSelectedChannel}
          projects={projects}
          channels={channelsData?.channels || []}
        />

        {/* Kanban Columns */}
        <div className="px-8 py-8">
          <div className="grid grid-cols-3 items-start gap-8">
            {COLUMNS.map((column) => {
              const tasks = groupedTasks[column.id];
              return (
                <KanbanColumn
                  key={column.id}
                  column={column}
                  tasks={tasks}
                  columnId={column.id}
                  onAssign={(task) => {
                    setSelectedTaskForAssignment(task);
                    setPeopleDirectoryOpen(true);
                  }}
                  onDelete={(taskId) => setDeleteTaskId(taskId)}
                  onCardClick={(task) => setSelectedTaskForDetail(task)}
                  onCreateTask={async (taskData) => {
                    try {
                      await createTaskMutation.mutateAsync({
                        ...taskData,
                        status: column.id,
                      });
                      toast.success('Task created');
                    } catch (error) {
                      toast.error(
                        `Failed to create task: ${error instanceof Error ? error.message : 'Unknown error'}`
                      );
                    }
                  }}
                  users={usersData?.users || []}
                  projects={projects}
                  getInitials={getInitials}
                />
              );
            })}
          </div>
        </div>

        {/* Drag Overlay */}
        <DragOverlay>
          {activeTask ? (
            <TaskCard
              task={activeTask}
              isDragging
              onAssign={() => {}}
              onDelete={() => {}}
              onCardClick={() => {}}
              users={usersData?.users || []}
              getInitials={getInitials}
            />
          ) : null}
        </DragOverlay>

        {/* People Directory for Task Assignment */}
        <AssignTaskDialog
          task={selectedTaskForAssignment}
          isOpen={peopleDirectoryOpen && !!selectedTaskForAssignment}
          onClose={() => {
            setSelectedTaskForAssignment(null);
            setPeopleDirectoryOpen(false);
          }}
          onAssign={handleAssignTask}
        />

        {/* Delete Confirmation Dialog */}
        <DeleteTaskDialog
          taskId={deleteTaskId}
          isOpen={!!deleteTaskId}
          onClose={() => setDeleteTaskId(null)}
          onConfirm={handleDeleteTask}
        />

        {/* Task Detail Modal */}
        <TaskDetailDialog
          task={selectedTaskForDetail}
          isOpen={!!selectedTaskForDetail}
          onClose={() => setSelectedTaskForDetail(null)}
          onAssign={(task) => {
            setSelectedTaskForDetail(null);
            setSelectedTaskForAssignment(task);
            setPeopleDirectoryOpen(true);
          }}
          onDelete={(taskId) => {
            setDeleteTaskId(taskId);
            setSelectedTaskForDetail(null);
          }}
          getInitials={getInitials}
        />
      </div>
    </DndContext>
  );
}
