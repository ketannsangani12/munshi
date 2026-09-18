import { LogOut, Menu, User as UserIcon } from "lucide-react";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuth } from "@/features/auth/useAuth";

function initialsFor(name: string): string {
  const parts = name.trim().split(/\s+/);
  const initials = parts.slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "");
  return initials.join("") || "?";
}

interface HeaderProps {
  onOpenMobileNav: () => void;
}

/** Top bar: mobile menu toggle + current-user menu with sign out. */
export function Header({ onOpenMobileNav }: HeaderProps) {
  const { user, logout } = useAuth();

  return (
    <header className="border-border bg-card flex h-16 shrink-0 items-center justify-between border-b px-4 sm:px-6">
      <Button
        variant="ghost"
        size="icon"
        className="lg:hidden"
        onClick={onOpenMobileNav}
        aria-label="Open navigation"
      >
        <Menu className="size-5" />
      </Button>

      <div className="ml-auto flex items-center gap-3">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="focus-visible:ring-ring flex items-center gap-2 rounded-full outline-none focus-visible:ring-2"
            >
              <Avatar>
                <AvatarFallback>
                  {user ? initialsFor(user.name) : <UserIcon className="size-4" />}
                </AvatarFallback>
              </Avatar>
              <span className="text-foreground hidden text-sm font-medium sm:inline">
                {user?.name}
              </span>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>
              <p className="text-foreground font-medium">{user?.name}</p>
              <p className="text-muted-foreground text-xs font-normal">{user?.email}</p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => void logout()}>
              <LogOut className="size-4" />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
