'use client';

import { useState } from 'react';
import Image from 'next/image';
import { Search } from 'lucide-react';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Input } from '@/components/ui/input';
import type { User } from '@/lib/api/types';
import { useUsers } from '@/lib/hooks/use-users';

interface PeopleDirectoryProps {
  onSelectUser: (user: User) => void;
  showLogo?: boolean;
}

export function PeopleDirectory({
  onSelectUser,
  showLogo = false,
}: PeopleDirectoryProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const { data: usersData, isLoading } = useUsers();

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map((n) => n[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  const filteredUsers =
    usersData?.users.filter((user) => {
      if (!searchQuery.trim()) return true;
      const query = searchQuery.toLowerCase();
      return (
        user.name.toLowerCase().includes(query) ||
        user.real_name.toLowerCase().includes(query) ||
        user.display_name?.toLowerCase().includes(query) ||
        user.email?.toLowerCase().includes(query)
      );
    }) || [];

  if (isLoading) {
    return (
      <div className="text-muted-foreground py-8 text-center text-sm">
        Loading users...
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Logo */}
      {showLogo && (
        <div className="flex flex-col items-center gap-2 pb-2">
          <Image
            src="/logo.svg"
            alt="Logo"
            className="rounded-full bg-emerald-50 p-2.5"
            width={48}
            height={48}
          />
          <span className="text-md font-medium">People Directory</span>
        </div>
      )}

      {/* Search */}
      <div className="relative">
        <Search className="text-muted-foreground absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2" />
        <Input
          placeholder="Search people..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="h-9 pl-9 text-sm"
        />
      </div>

      {/* User List */}
      <div className="max-h-[300px] space-y-1 overflow-y-auto">
        {filteredUsers.length === 0 ? (
          <div className="text-muted-foreground py-8 text-center text-sm">
            No users found
          </div>
        ) : (
          filteredUsers.map((user) => (
            <button
              key={user.id}
              onClick={() => onSelectUser(user)}
              className="hover:bg-muted flex w-full items-center gap-2.5 rounded-md p-2 text-left transition-colors"
            >
              <Avatar className="h-8 w-8">
                <AvatarFallback className="text-xs">
                  {getInitials(
                    user.display_name || user.real_name || user.name
                  )}
                </AvatarFallback>
              </Avatar>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">
                  {user.display_name || user.real_name || user.name}
                </div>
                {user.email && (
                  <div className="text-muted-foreground truncate text-xs">
                    {user.email}
                  </div>
                )}
              </div>
            </button>
          ))
        )}
      </div>
    </div>
  );
}
