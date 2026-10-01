import { useState } from "react";
import { ChevronRight } from "lucide-react";
import { Link, useLocation } from "react-router";

import { NAV_SECTIONS, type NavItem, type NavSection } from "@/lib/navigation";
import { cn } from "@/lib/utils";

interface SidebarProps {
  /** Called after a nav link is clicked — used to close the mobile drawer. */
  onNavigate?: () => void;
}

const ALL_ITEMS = NAV_SECTIONS.flatMap((section) => section.items);

/**
 * The nav item for the current page: the longest ``to`` that is the path
 * itself or a parent of it, so ``/settings/payment-terms`` highlights
 * Payment Terms only, while ``/sales/invoices/12`` still highlights Invoices.
 */
function findActiveItem(pathname: string): NavItem | undefined {
  return ALL_ITEMS.filter(
    (item) => pathname === item.to || pathname.startsWith(`${item.to}/`),
  ).sort((a, b) => b.to.length - a.to.length)[0];
}

/**
 * Sidebar navigation content, shared by the desktop rail and the mobile
 * drawer (see AppLayout). Labelled sections are accordion groups — one open
 * at a time, and the group holding the current page opens on navigation —
 * so the menu fits without scrolling as modules are added.
 */
export function Sidebar({ onNavigate }: SidebarProps) {
  const { pathname } = useLocation();
  const activeItem = findActiveItem(pathname);
  const activeGroup = NAV_SECTIONS.find(
    (section) => section.label && activeItem && section.items.includes(activeItem),
  )?.label;

  // A manual toggle only holds until the next navigation; then the group of
  // the new page takes over again. Derived at render, so no effect is needed.
  const [toggled, setToggled] = useState<{ pathname: string; group: string | null } | null>(null);
  const openGroup = toggled?.pathname === pathname ? toggled.group : (activeGroup ?? null);

  const toggleGroup = (label: string) =>
    setToggled({ pathname, group: openGroup === label ? null : label });

  return (
    <div className="bg-sidebar text-sidebar-foreground flex h-full flex-col">
      <div className="border-sidebar-border flex h-16 shrink-0 items-center gap-3 border-b px-5">
        <span className="bg-sidebar-primary text-sidebar-primary-foreground flex size-8 items-center justify-center rounded-lg text-sm font-bold">
          M
        </span>
        <div className="leading-tight">
          <p className="text-base font-semibold tracking-tight">Munshi</p>
          <p className="text-sidebar-foreground/60 text-xs">Business Manager</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Main">
        {NAV_SECTIONS.map((section, index) =>
          section.label ? (
            <NavGroup
              key={section.label}
              section={section}
              isOpen={openGroup === section.label}
              isActive={activeGroup === section.label}
              activeItem={activeItem}
              onToggle={() => toggleGroup(section.label!)}
              onNavigate={onNavigate}
            />
          ) : (
            section.items.map((item) => (
              <TopLevelLink
                key={`${index}-${item.to}`}
                item={item}
                isActive={item === activeItem}
                onNavigate={onNavigate}
              />
            ))
          ),
        )}
      </nav>
    </div>
  );
}

const rowClass =
  "flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors";
const idleClass =
  "text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground";
const selectedClass = "bg-sidebar-primary text-sidebar-primary-foreground shadow-sm";

function TopLevelLink({
  item,
  isActive,
  onNavigate,
}: {
  item: NavItem;
  isActive: boolean;
  onNavigate?: () => void;
}) {
  return (
    <Link
      to={item.to}
      onClick={onNavigate}
      aria-current={isActive ? "page" : undefined}
      className={cn(rowClass, isActive ? selectedClass : idleClass)}
    >
      <item.icon className="size-4 shrink-0" />
      {item.label}
    </Link>
  );
}

interface NavGroupProps {
  section: NavSection;
  isOpen: boolean;
  /** The current page is inside this group. */
  isActive: boolean;
  activeItem: NavItem | undefined;
  onToggle: () => void;
  onNavigate?: () => void;
}

function NavGroup({ section, isOpen, isActive, activeItem, onToggle, onNavigate }: NavGroupProps) {
  const Icon = section.icon;
  const panelId = `nav-group-${section.label!.toLowerCase().replace(/\s+/g, "-")}`;

  return (
    <div>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isOpen}
        aria-controls={panelId}
        className={cn(
          rowClass,
          isActive ? "text-sidebar-accent-foreground" : idleClass,
          isActive && "bg-sidebar-accent/60",
          "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
        )}
      >
        {Icon && <Icon className={cn("size-4 shrink-0", isActive && "text-sidebar-primary")} />}
        <span className="flex-1 text-left">{section.label}</span>
        <ChevronRight
          className={cn(
            "size-4 shrink-0 opacity-60 transition-transform duration-200",
            isOpen && "rotate-90",
          )}
        />
      </button>

      {/* grid-rows 0fr→1fr animates to the content's natural height. */}
      <div
        id={panelId}
        inert={!isOpen}
        className={cn(
          "grid transition-[grid-template-rows] duration-200 ease-out",
          isOpen ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
        )}
      >
        <div className="overflow-hidden">
          <ul className="border-sidebar-border mt-0.5 mb-1 ml-5 space-y-0.5 border-l pl-2">
            {section.items.map((item) => {
              const selected = item === activeItem;
              return (
                <li key={item.to}>
                  <Link
                    to={item.to}
                    onClick={onNavigate}
                    aria-current={selected ? "page" : undefined}
                    className={cn(
                      "block rounded-md px-3 py-1.5 text-sm transition-colors",
                      selected ? cn(selectedClass, "font-medium") : idleClass,
                    )}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </div>
  );
}
