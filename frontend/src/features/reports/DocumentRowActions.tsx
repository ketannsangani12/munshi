import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Download, History, MoreHorizontal, Pencil, Printer } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { PaymentModeBadge } from "@/features/payments/PaymentModeBadge";
import { PaymentOutStatusBadge } from "@/features/payments/PaymentOutStatusBadge";
import { PaymentStatusBadge } from "@/features/payments/PaymentStatusBadge";
import { toApiError } from "@/services/apiClient";
import {
  cancelPurchaseBill,
  downloadPurchaseBillPdf,
  getPurchaseBill,
} from "@/services/purchaseBillService";
import { cancelInvoice, downloadInvoicePdf, getInvoice } from "@/services/salesInvoiceService";
import type { PaymentInStatus, PaymentMode, PaymentOutStatus } from "@/types/payment";
import type { ReportRow } from "@/types/report";

import { formatReportValue } from "./report-format";

/** What the history dialog needs from either document's detail endpoint. */
interface DocumentHistory {
  total: string;
  paid: string;
  balance: string;
  payments: {
    payment_id: number;
    payment_number: string;
    payment_date: string;
    payment_mode: PaymentMode;
    payment_status: string;
    amount: string;
  }[];
}

interface DocumentKind {
  noun: string;
  basePath: string;
  paymentPath: string;
  paidLabel: string;
  cacheKey: string;
  cancelDescription: (number: string) => string;
  cancel: (id: number) => Promise<unknown>;
  download: (id: number, number: string) => Promise<void>;
  fetchHistory: (id: number) => Promise<DocumentHistory>;
  StatusBadge: (props: { status: string }) => React.ReactNode;
}

const OUTSTANDING_NOTE =
  "It will be kept for record-keeping but will no longer count as outstanding. This cannot be undone.";

/** The invoice and bill variants — each through its own module's existing API. */
const KINDS: Record<"invoice" | "bill", DocumentKind> = {
  invoice: {
    noun: "invoice",
    basePath: "/sales/invoices",
    paymentPath: "/payments/in",
    paidLabel: "Received",
    cacheKey: "sales-invoices",
    cancelDescription: (number) => `This marks ${number} as cancelled. ${OUTSTANDING_NOTE}`,
    cancel: cancelInvoice,
    download: downloadInvoicePdf,
    fetchHistory: async (id) => {
      const invoice = await getInvoice(id);
      return {
        total: invoice.grand_total,
        paid: invoice.paid_amount,
        balance: invoice.balance_amount,
        payments: invoice.payment_history,
      };
    },
    StatusBadge: ({ status }) => <PaymentStatusBadge status={status as PaymentInStatus} />,
  },
  bill: {
    noun: "bill",
    basePath: "/purchases/bills",
    paymentPath: "/payments/out",
    paidLabel: "Paid",
    cacheKey: "purchase-bills",
    cancelDescription: (number) => `This marks ${number} as cancelled. ${OUTSTANDING_NOTE}`,
    cancel: cancelPurchaseBill,
    download: downloadPurchaseBillPdf,
    fetchHistory: async (id) => {
      const bill = await getPurchaseBill(id);
      return {
        total: bill.total_amount,
        paid: bill.paid_amount,
        balance: bill.balance_amount,
        payments: bill.payment_history,
      };
    },
    StatusBadge: ({ status }) => <PaymentOutStatusBadge status={status as PaymentOutStatus} />,
  },
};

/**
 * The Sales / Purchase Report row menu — the Invoices / Purchase Bills
 * list's actions (minus Duplicate), through each module's own API, so the
 * report itself stays read-only. Report rows are never drafts, so
 * "View/Edit" opens the document, whose page offers editing whenever allowed.
 */
export function DocumentRowActions({ row, kind }: { row: ReportRow; kind: "invoice" | "bill" }) {
  const config = KINDS[kind];
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [historyOpen, setHistoryOpen] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const id = Number(row.id);
  const number = String(row.number);
  const cancellable = row.status !== "CANCELLED" && row.status !== "DRAFT";

  const cancelMutation = useMutation({
    mutationFn: () => config.cancel(id),
    onSuccess: () => {
      toast.success(`${config.noun[0].toUpperCase()}${config.noun.slice(1)} cancelled.`);
      // The report drops it (cancelled documents never count) and the list updates.
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
      void queryClient.invalidateQueries({ queryKey: [config.cacheKey] });
      setConfirmCancel(false);
    },
    onError: (error) => {
      toast.error(toApiError(error).message);
      setConfirmCancel(false);
    },
  });

  const handleDownload = async () => {
    setDownloading(true);
    try {
      await config.download(id, number);
    } catch (error) {
      toast.error(toApiError(error).message);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label={`Actions for ${number}`}>
            <MoreHorizontal className="size-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => navigate(`${config.basePath}/${id}`)}>
            <Pencil className="size-4" />
            View/Edit
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setHistoryOpen(true)}>
            <History className="size-4" />
            View History
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() => window.open(`${config.basePath}/${id}/print`, "_blank")}
          >
            <Printer className="size-4" />
            Print
          </DropdownMenuItem>
          <DropdownMenuItem disabled={downloading} onSelect={() => void handleDownload()}>
            <Download className="size-4" />
            Download PDF
          </DropdownMenuItem>
          {cancellable && (
            <DropdownMenuItem onSelect={() => setConfirmCancel(true)}>
              <Ban className="size-4" />
              Cancel
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <PaymentHistoryDialog
        config={config}
        documentId={id}
        documentNumber={number}
        open={historyOpen}
        onOpenChange={setHistoryOpen}
      />

      <ConfirmDialog
        open={confirmCancel}
        onOpenChange={setConfirmCancel}
        title={`Cancel ${config.noun}`}
        description={config.cancelDescription(number)}
        confirmLabel={`Cancel ${config.noun[0].toUpperCase()}${config.noun.slice(1)}`}
        variant="destructive"
        isLoading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
      />
    </>
  );
}

function PaymentHistoryDialog({
  config,
  documentId,
  documentNumber,
  open,
  onOpenChange,
}: {
  config: DocumentKind;
  documentId: number;
  documentNumber: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  // The document's own detail endpoint — its payment history and balance
  // exactly as its page shows them. Fetched only once opened.
  const { data, isLoading, isError, error } = useQuery({
    queryKey: [config.cacheKey, "history", documentId],
    queryFn: () => config.fetchHistory(documentId),
    enabled: open,
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Payment History — {documentNumber}</DialogTitle>
          <DialogDescription>
            {config.noun === "bill"
              ? "Payments made against this bill."
              : "Payments received against this invoice."}
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-10 w-full" />
            ))}
          </div>
        ) : isError ? (
          <p className="text-destructive text-sm">{toApiError(error).message}</p>
        ) : data ? (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3 text-sm">
              <Figure label="Amount" value={data.total} />
              <Figure label={config.paidLabel} value={data.paid} />
              <Figure label="Balance" value={data.balance} />
            </div>

            {data.payments.length === 0 ? (
              <p className="text-muted-foreground text-sm">
                {config.noun === "bill"
                  ? "No payments made against this bill yet."
                  : "No payments received against this invoice yet."}
              </p>
            ) : (
              <div className="overflow-x-auto rounded-lg border">
                <Table className="min-w-[560px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Payment No</TableHead>
                      <TableHead>Date</TableHead>
                      <TableHead>Mode</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="text-right">Amount</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.payments.map((entry) => (
                      <TableRow key={entry.payment_id}>
                        <TableCell className="font-medium">
                          <Link
                            to={`${config.paymentPath}/${entry.payment_id}`}
                            className="text-primary hover:underline"
                          >
                            {entry.payment_number}
                          </Link>
                        </TableCell>
                        <TableCell>{formatReportValue("date", entry.payment_date)}</TableCell>
                        <TableCell>
                          <PaymentModeBadge mode={entry.payment_mode} />
                        </TableCell>
                        <TableCell>
                          <config.StatusBadge status={entry.payment_status} />
                        </TableCell>
                        <TableCell className="text-right font-medium tabular-nums">
                          {formatReportValue("money", entry.amount)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-muted/50 rounded-md p-3">
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="font-semibold tabular-nums">{formatReportValue("money", value)}</p>
    </div>
  );
}
