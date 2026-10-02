import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2, Pencil } from "lucide-react";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EditFirmDialog } from "@/features/company/EditFirmDialog";
import { toApiError } from "@/services/apiClient";
import { getCompanyProfile } from "@/services/companyService";
import { BUSINESS_TYPE_LABELS } from "@/types/company";

function Detail({ label, value }: { label: string; value?: string }) {
  return (
    <div>
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="text-foreground text-sm whitespace-pre-line">{value || "—"}</p>
    </div>
  );
}

/** Settings → General: the firm profile printed on invoices. */
export default function SettingsPage() {
  const [editing, setEditing] = useState(false);
  const {
    data: firm,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["company-profile"],
    queryFn: getCompanyProfile,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Your firm's details, printed on invoices and other documents."
      />

      {isLoading ? (
        <Skeleton className="h-64" />
      ) : isError || !firm ? (
        <ErrorState message={toApiError(error).message} onRetry={() => void refetch()} />
      ) : (
        <>
          <Card>
            <CardHeader className="flex-row items-start justify-between gap-4">
              <div className="space-y-1.5">
                <CardTitle>Firm Profile</CardTitle>
                <CardDescription>Shown on the letterhead of printed invoices.</CardDescription>
              </div>
              <Button onClick={() => setEditing(true)}>
                <Pencil className="size-4" />
                Edit Firm
              </Button>
            </CardHeader>
            <CardContent className="grid gap-6 sm:grid-cols-[auto_1fr]">
              <div className="bg-muted/40 flex size-28 items-center justify-center overflow-hidden rounded-xl border">
                {firm.logo_url ? (
                  <img
                    src={firm.logo_url}
                    alt={`${firm.name} logo`}
                    className="size-full object-contain"
                  />
                ) : (
                  <Building2 className="text-muted-foreground size-10" aria-hidden />
                )}
              </div>
              <div className="space-y-4">
                <div>
                  <p className="text-foreground text-lg font-semibold">{firm.name}</p>
                  {firm.description && (
                    <p className="text-muted-foreground text-sm">{firm.description}</p>
                  )}
                </div>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <Detail label="GSTIN" value={firm.gstin} />
                  <Detail label="Phone No." value={firm.phone} />
                  <Detail label="Email ID" value={firm.email} />
                  <Detail
                    label="Business Address"
                    value={[firm.address, firm.pincode].filter(Boolean).join(" - ")}
                  />
                  <Detail label="State" value={firm.state} />
                  <Detail
                    label="Business Type"
                    value={firm.business_type ? BUSINESS_TYPE_LABELS[firm.business_type] : ""}
                  />
                  <Detail label="Business Category" value={firm.business_category} />
                  {firm.additional_fields.map((field) => (
                    <Detail key={field.label} label={field.label} value={field.value} />
                  ))}
                </div>
                {firm.signature_url && (
                  <div>
                    <p className="text-muted-foreground text-xs">Signature</p>
                    <img
                      src={firm.signature_url}
                      alt="Authorised signature"
                      className="mt-1 h-16 rounded-md border bg-white object-contain p-1"
                    />
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          <EditFirmDialog open={editing} onOpenChange={setEditing} profile={firm} />
        </>
      )}
    </div>
  );
}
