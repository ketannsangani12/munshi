import { LayoutDashboard } from "lucide-react";

import { PlaceholderPage } from "@/components/common/PlaceholderPage";

export default function DashboardPage() {
  return (
    <PlaceholderPage
      icon={LayoutDashboard}
      title="Dashboard"
      description="A snapshot of your business — sales, payments, and outstanding balances."
      emptyStateTitle="Dashboard coming soon"
      emptyStateDescription="Once Sales, Purchases and Payments are built, this page will summarize them here."
    />
  );
}
