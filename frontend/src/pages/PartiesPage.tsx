import { useCallback, useState } from "react";
import { Plus, Truck, Users } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  DEFAULT_PARTY_FILTERS,
  PartyFilters,
  type PartyFiltersValue,
} from "@/features/parties/PartyFilters";
import { PartyListTable } from "@/features/parties/PartyListTable";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { cn } from "@/lib/utils";

type PartyTab = "CUSTOMER" | "SUPPLIER";

/** Small live-count pill shown inside a tab trigger, e.g. "Customers 12". */
function TabCount({ count, active }: { count: number | null; active: boolean }) {
  if (count === null) return null;

  return (
    <span
      className={cn(
        "ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-xs font-semibold tabular-nums transition-colors",
        active ? "bg-primary/10 text-primary" : "bg-foreground/10 text-muted-foreground",
      )}
    >
      {count}
    </span>
  );
}

export default function PartiesPage() {
  const [activeTab, setActiveTab] = useState<PartyTab>("CUSTOMER");
  const [filters, setFilters] = useState<PartyFiltersValue>(DEFAULT_PARTY_FILTERS);
  const [customerCount, setCustomerCount] = useState<number | null>(null);
  const [supplierCount, setSupplierCount] = useState<number | null>(null);

  const debouncedSearch = useDebouncedValue(filters.search, 300);

  // Stable references so PartyListTable's count-reporting effect only fires
  // when the fetched count itself changes, not on every parent re-render.
  const handleCustomerCount = useCallback((count: number) => setCustomerCount(count), []);
  const handleSupplierCount = useCallback((count: number) => setSupplierCount(count), []);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Parties"
        description="Manage customers and suppliers."
        action={
          <Button asChild>
            <Link to="/parties/new">
              <Plus className="size-4" />
              Add Party
            </Link>
          </Button>
        }
      />

      <PartyFilters value={filters} onChange={setFilters} />

      <Tabs value={activeTab} onValueChange={(value) => setActiveTab(value as PartyTab)}>
        <TabsList className="h-11 w-full gap-1 sm:w-fit">
          <TabsTrigger value="CUSTOMER" className="gap-2 px-4 text-sm">
            <Users className="size-4" />
            Customers
            <TabCount count={customerCount} active={activeTab === "CUSTOMER"} />
          </TabsTrigger>
          <TabsTrigger value="SUPPLIER" className="gap-2 px-4 text-sm">
            <Truck className="size-4" />
            Suppliers
            <TabCount count={supplierCount} active={activeTab === "SUPPLIER"} />
          </TabsTrigger>
        </TabsList>

        <TabsContent value="CUSTOMER">
          <PartyListTable
            key={`${debouncedSearch}-${filters.status}`}
            tab="CUSTOMER"
            entityLabel="customer"
            search={debouncedSearch}
            status={filters.status}
            onCountChange={handleCustomerCount}
          />
        </TabsContent>

        <TabsContent value="SUPPLIER">
          <PartyListTable
            key={`${debouncedSearch}-${filters.status}`}
            tab="SUPPLIER"
            entityLabel="supplier"
            search={debouncedSearch}
            status={filters.status}
            onCountChange={handleSupplierCount}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
