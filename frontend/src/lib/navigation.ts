import type { LucideIcon } from "lucide-react";
import {
  BadgeIndianRupee,
  BookOpen,
  BookText,
  Calculator,
  CalendarClock,
  CalendarDays,
  ClipboardList,
  Clock,
  Cog,
  Factory,
  FileMinus,
  FilePlus2,
  FileText,
  HandCoins,
  Hourglass,
  Landmark,
  LayoutDashboard,
  Library,
  List,
  Package,
  Percent,
  Receipt,
  ScrollText,
  Settings,
  ShoppingBag,
  ShoppingCart,
  TrendingDown,
  TrendingUp,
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
  /** Icon for the collapsible group header; required alongside ``label``. */
  icon?: LucideIcon;
  items: NavItem[];
}

/**
 * Sidebar navigation. A labelled section renders as a collapsible group
 * (see Sidebar); an unlabelled one as a single top-level link.
 */
export const NAV_SECTIONS: NavSection[] = [
  {
    items: [{ label: "Dashboard", to: "/dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Masters",
    icon: Library,
    items: [
      { label: "Parties", to: "/parties", icon: Users },
      { label: "Items", to: "/items", icon: Package },
    ],
  },
  {
    label: "Job Work",
    icon: Factory,
    items: [
      { label: "Dashboard", to: "/job-work/dashboard", icon: LayoutDashboard },
      { label: "Job Work Entries", to: "/job-work/entries", icon: ClipboardList },
      { label: "Machines", to: "/job-work/machines", icon: Cog },
      { label: "Karigars", to: "/job-work/karigars", icon: Users },
    ],
  },
  {
    label: "Sales",
    icon: TrendingUp,
    items: [
      { label: "Invoices", to: "/sales/invoices", icon: FileText },
      { label: "Credit Notes", to: "/credit-notes", icon: FileMinus },
    ],
  },
  {
    label: "Purchase",
    icon: ShoppingBag,
    items: [
      { label: "Bills", to: "/purchases/bills", icon: ShoppingCart },
      { label: "Debit Notes", to: "/debit-notes", icon: FilePlus2 },
    ],
  },
  {
    label: "Payments",
    icon: Wallet,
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
    icon: Landmark,
    items: [
      { label: "Accounts", to: "/banking/accounts", icon: Landmark },
      { label: "Ledger", to: "/banking/ledger", icon: ScrollText },
    ],
  },
  {
    label: "Accounting",
    icon: Calculator,
    items: [
      { label: "Party Ledger", to: "/party-ledger", icon: BookOpen },
      { label: "Receivables", to: "/receivables", icon: HandCoins },
      { label: "Payables", to: "/payables", icon: TrendingDown },
    ],
  },
  {
    label: "Inventory",
    icon: Warehouse,
    items: [
      { label: "Overview", to: "/inventory", icon: Warehouse },
      { label: "Stock Adjustments", to: "/stock-adjustments", icon: ClipboardList },
    ],
  },
  {
    label: "Reports",
    icon: BookText,
    items: [
      { label: "All Reports", to: "/reports", icon: BookText },
      { label: "Sales", to: "/reports/sales", icon: TrendingUp },
      { label: "Purchase", to: "/reports/purchases", icon: ShoppingBag },
      { label: "Day Book", to: "/reports/day-book", icon: CalendarDays },
      { label: "All Transactions", to: "/reports/all-transactions", icon: List },
      { label: "Sale Aging", to: "/reports/sale-aging", icon: Clock },
      { label: "Purchase Aging", to: "/reports/purchase-aging", icon: Hourglass },
      { label: "Payment In", to: "/reports/payment-in", icon: Wallet },
      { label: "Payment Out", to: "/reports/payment-out", icon: BadgeIndianRupee },
      { label: "Expenses", to: "/reports/expenses", icon: Receipt },
      { label: "Bank/Cash", to: "/reports/bank-cash", icon: Landmark },
      { label: "Stock", to: "/reports/stock", icon: Package },
      { label: "GST / Tax Summary", to: "/reports/tax", icon: Percent },
    ],
  },
  {
    label: "Settings",
    icon: Settings,
    items: [
      { label: "General", to: "/settings", icon: Settings },
      { label: "Payment Terms", to: "/settings/payment-terms", icon: CalendarClock },
    ],
  },
];
