import { NavLink } from "react-router";

import { NAV_SECTIONS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

interface SidebarProps {
  /** Called after a nav link is clicked — used to close the mobile drawer. */
  onNavigate?: () => void;
}

/**
 * Sidebar navigation content, shared by the desktop rail and the mobile
 * drawer (see AppLayout). Menu items are placeholders for now — each links
 * to a route that renders a "coming soon" page until its module is built.
 */
export function Sidebar({ onNavigate }: SidebarProps) {
  return (
    <div className="bg-sidebar text-sidebar-foreground flex h-full flex-col">
      <div className="border-sidebar-border flex h-16 shrink-0 items-center gap-2 border-b px-6">
        <span className="text-lg font-semibold tracking-tight">Munshi</span>
        <span className="text-sidebar-foreground/60 text-xs">Business Manager</span>
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {NAV_SECTIONS.map((section, index) => (
          <div key={section.label ?? `section-${index}`}>
            {section.label && (
              <p className="text-sidebar-foreground/50 mb-1 px-3 text-xs font-medium tracking-wider uppercase">
                {section.label}
              </p>
            )}
            <ul className="space-y-0.5">
              {section.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-all",
                        isActive
                          ? "bg-sidebar-primary text-sidebar-primary-foreground shadow-sm"
                          : "text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                      )
                    }
                  >
                    <item.icon className="size-4 shrink-0" />
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
    </div>
  );
}
