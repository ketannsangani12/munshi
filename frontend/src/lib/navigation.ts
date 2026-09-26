import type { LucideIcon } from "lucide-react";
import {
  BadgeIndianRupee,
  BookOpen,
  BookText,
  CalendarClock,
  ClipboardList,
  FileMinus,
  FilePlus2,
  FileText,
  HandCoins,
  Landmark,
  LayoutDashboard,
  Package,
  Receipt,
  Settings,
  ShoppingCart,
  TrendingDown,
  Users,
  Warehouse,
  Wallet,
} from "lucide-react";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
}

export interface NavSection {
  /** Omit for a section that renders as a single top-level link (e.g. Dashboard). */
  label?: string;
  items: NavItem[];
}

/**
 * Sidebar navigation. These are placeholders for future modules — the
 * routes already exist and render a "coming soon" page (see src/pages).
 */
export const NAV_SECTIONS: NavSection[] = [
  {
    items: [{ label: "Dashboard", to: "/dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Masters",
    items: [
      { label: "Parties", to: "/parties", icon: Users },
      { label: "Items", to: "/items", icon: Package },
    ],
  },
  {
    label: "Sales",
    items: [
      { label: "Invoices", to: "/sales/invoices", icon: FileText },
      { label: "Credit Notes", to: "/credit-notes", icon: FileMinus },
    ],
  },
  {
    label: "Purchase",
    items: [
      { label: "Bills", to: "/purchases/bills", icon: ShoppingCart },
      { label: "Debit Notes", to: "/debit-notes", icon: FilePlus2 },
    ],
  },
  {
    label: "Payments",
    items: [
      { label: "Payment In", to: "/payments/in", icon: Wallet },
      { label: "Payment Out", to: "/payments/out", icon: BadgeIndianRupee },
    ],
  },
  {
    items: [{ label: "Expenses", to: "/expenses", icon: Receipt }],
  },
  {
    label: "Banking",
    items: [{ label: "Accounts", to: "/banking/accounts", icon: Landmark }],
  },
  {
    label: "Accounting",
    items: [
      { label: "Party Ledger", to: "/party-ledger", icon: BookOpen },
      { label: "Receivables", to: "/receivables", icon: HandCoins },
      { label: "Payables", to: "/payables", icon: TrendingDown },
    ],
  },
  {
    label: "Inventory",
    items: [
      { label: "Overview", to: "/inventory", icon: Warehouse },
      { label: "Stock Adjustments", to: "/stock-adjustments", icon: ClipboardList },
    ],
  },
  {
    items: [{ label: "Reports", to: "/reports", icon: BookText }],
  },
  {
    label: "Settings",
    items: [
      { label: "General", to: "/settings", icon: Settings },
      { label: "Payment Terms", to: "/settings/payment-terms", icon: CalendarClock },
    ],
  },
];
