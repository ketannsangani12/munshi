import type { LucideIcon } from "lucide-react";

import { EmptyState } from "@/components/common/EmptyState";
import { PageHeader } from "@/components/common/PageHeader";

interface PlaceholderPageProps {
  title: string;
  description: string;
  icon?: LucideIcon;
  emptyStateTitle?: string;
  emptyStateDescription?: string;
}

/**
 * Standard "module not built yet" page. Every business module route renders
 * this today; once a module is implemented, its page file swaps this out
 * for real filters/table/forms while keeping the same PageHeader.
 */
export function PlaceholderPage({
  title,
  description,
  icon,
  emptyStateTitle = "Coming soon",
  emptyStateDescription = "This module hasn't been built yet. Check back after it ships.",
}: PlaceholderPageProps) {
  return (
    <div className="space-y-6">
      <PageHeader title={title} description={description} />
      <EmptyState icon={icon} title={emptyStateTitle} description={emptyStateDescription} />
    </div>
  );
}
