import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/features/auth/useAuth";
import { formatReportValue } from "@/features/reports/report-format";
import { formatDate, formatDateTime } from "@/lib/utils";
import { toApiError } from "@/services/apiClient";
import { createDelivery, deliveryKeys, listDeliveries } from "@/services/jobWorkDeliveryService";
import { entryKeys } from "@/services/jobWorkEntryService";
import type { JobWorkDeliveryPayload } from "@/types/jobWorkDelivery";
import type { JobWorkEntry } from "@/types/jobWorkEntry";

import { canManageJobWorkProduction } from "./assignment-rules";

function localToday() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export function JobWorkDeliveryPanel({ entry }: { entry: JobWorkEntry }) {
  const client = useQueryClient();
  const { user } = useAuth();
  const canDeliver = canManageJobWorkProduction(user?.role);
  const [challan, setChallan] = useState("");
  const [date, setDate] = useState(localToday);
  const [quantity, setQuantity] = useState("");
  const [notes, setNotes] = useState("");
  const history = useQuery({ queryKey: deliveryKeys.list(entry.id), queryFn: () => listDeliveries(entry.id) });
  const mutation = useMutation({
    mutationFn: (payload: JobWorkDeliveryPayload) => createDelivery(entry.id, payload),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: entryKeys.all });
      void client.invalidateQueries({ queryKey: deliveryKeys.list(entry.id) });
      setChallan(""); setQuantity(""); setNotes(""); setDate(localToday());
      toast.success("Delivery recorded.");
    },
    onError: (failure) => {
      const error = toApiError(failure);
      const detail = Object.values(error.details ?? {}).flat().join(" ");
      toast.error(detail || error.message);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending || Number(quantity) <= 0 || Number(quantity) > Number(entry.available_ready_quantity)) return;
    mutation.mutate({ challan_number: challan.trim(), delivery_date: date, quantity, notes: notes.trim() });
  }
  const summary = [
    ["Received Quantity", entry.received_quantity],
    ["Production Completed", entry.completed_quantity],
    ["Ready to Deliver", entry.available_ready_quantity],
    ["Delivered", entry.delivered_quantity],
    ["Remaining to Deliver", entry.remaining_to_deliver_quantity],
    ["Remaining Production", entry.remaining_production_quantity],
  ];
  return (
    <section className="space-y-4" aria-labelledby="delivery-heading">
      <h2 id="delivery-heading" className="text-lg font-semibold">Delivery Tracking</h2>
      <Card>
        <CardHeader><CardTitle>Quantity Summary</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,9rem),1fr))] gap-2 text-sm">
          {summary.map(([label, value]) => <div key={label} className="bg-muted/60 rounded-md p-3"><p className="text-muted-foreground text-xs">{label}</p><p className="mt-1 font-semibold tabular-nums">{formatReportValue("quantity", value)} {entry.unit_name}</p></div>)}
          <div className="bg-muted/60 rounded-md p-3"><p className="text-muted-foreground text-xs">Delivery Status</p><p className="mt-1 font-semibold">{entry.delivery_status.replace(/_/g, " ")}</p></div>
        </CardContent>
      </Card>
      {canDeliver && Number(entry.available_ready_quantity) > 0 && (
        <Card>
          <CardHeader><CardTitle>Record Delivery</CardTitle></CardHeader>
          <CardContent>
            <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit}>
              <div className="space-y-1"><Label htmlFor="delivery-challan">Physical Delivery Challan Number</Label><Input id="delivery-challan" required maxLength={100} value={challan} onChange={(event) => setChallan(event.target.value)} /></div>
              <div className="space-y-1"><Label htmlFor="delivery-date">Delivery Date</Label><Input id="delivery-date" type="date" required value={date} onChange={(event) => setDate(event.target.value)} /></div>
              <div className="space-y-1"><Label htmlFor="delivery-quantity">Quantity ({entry.unit_name})</Label><Input id="delivery-quantity" type="number" min="0.001" step="0.001" max={entry.available_ready_quantity} required value={quantity} onChange={(event) => setQuantity(event.target.value)} /><Button type="button" size="sm" variant="link" className="h-auto px-0" onClick={() => setQuantity(entry.available_ready_quantity)}>Deliver all ready quantity ({entry.available_ready_quantity})</Button></div>
              <div className="space-y-1"><Label htmlFor="delivery-notes">Notes</Label><Textarea id="delivery-notes" value={notes} onChange={(event) => setNotes(event.target.value)} /></div>
              <div className="sm:col-span-2"><Button type="submit" disabled={mutation.isPending || !challan.trim() || !date || Number(quantity) <= 0 || Number(quantity) > Number(entry.available_ready_quantity)}>{mutation.isPending ? "Saving…" : "Record Delivery"}</Button></div>
            </form>
          </CardContent>
        </Card>
      )}
      <Card>
        <CardHeader><CardTitle>Delivery History · Total {formatReportValue("quantity", entry.delivered_quantity)} {entry.unit_name}</CardTitle></CardHeader>
        <CardContent>
          {history.isPending ? <LoadingState label="Loading delivery history…" /> : history.isError ? <ErrorState message={toApiError(history.error).message} onRetry={() => void history.refetch()} /> : history.data.count === 0 ? <EmptyState title="No deliveries recorded." description="Recorded physical delivery challans will appear here." /> : <ul className="divide-y">{history.data.results.map((delivery) => <li key={delivery.id} className="grid gap-1 py-3 text-sm sm:grid-cols-4"><span className="font-medium">Challan {delivery.challan_number}</span><span>{formatDate(delivery.delivery_date)}</span><span>{formatReportValue("quantity", delivery.quantity)} {entry.unit_name}</span><span className="text-muted-foreground">{delivery.created_by_name || "Former user"} · {formatDateTime(delivery.created_at)}</span>{delivery.notes && <p className="text-muted-foreground whitespace-pre-wrap sm:col-span-4">{delivery.notes}</p>}</li>)}</ul>}
        </CardContent>
      </Card>
    </section>
  );
}
