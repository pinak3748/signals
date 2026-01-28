'use client';

import Image from 'next/image';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Activity, Folder, LayoutGrid, Phone, Settings } from 'lucide-react';
import { cn } from '@/lib/utils';

const navItems = [
  {
    title: 'Signals',
    href: '/',
    icon: Activity,
  },
  {
    title: 'Kanban Board',
    href: '/kanban',
    icon: LayoutGrid,
  },
  {
    title: 'Projects',
    href: '/projects',
    icon: Folder,
  },
  {
    title: 'Audios',
    href: '/calls',
    icon: Phone,
  },
  {
    title: 'Settings',
    href: '/settings',
    icon: Settings,
  },
];

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <aside className="border-sidebar-border bg-sidebar flex w-60 flex-col border-r">
      <div className="border-sidebar-border flex gap-2 border-b px-4 py-3.5">
        <Image src="/logo.svg" alt="Logo" width={24} height={24} />
        <h1 className="text-sidebar-foreground text-lg font-bold">Signals</h1>
      </div>
      <nav className="flex-1 p-3">
        <ul className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = pathname === item.href;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className={cn(
                    'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors',
                    isActive
                      ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                      : 'text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground'
                  )}
                >
                  <Icon className="size-4" />
                  <span>{item.title}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </aside>
  );
}
