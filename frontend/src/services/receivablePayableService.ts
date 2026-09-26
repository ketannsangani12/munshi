import { apiClient } from "./apiClient";
import type { PaginatedResponse } from "@/types/api";
import type {
  PayableBillRow,
  PayableListParams,
  PayableSummary,
  PayableSummaryParams,
  PayableSupplierListParams,
  PayableSupplierRow,
  ReceivableCustomerListParams,
  ReceivableCustomerRow,
  ReceivableInvoiceRow,
  ReceivableListParams,
  ReceivableSummary,
  ReceivableSummaryParams,
} from "@/types/receivablePayable";

// ---------------------------------------------------------------------------
// Receivable
// ---------------------------------------------------------------------------

/** GET /api/receivables/ */
export async function listReceivables(
  params: ReceivableListParams = {},
): Promise<PaginatedResponse<ReceivableInvoiceRow>> {
  const { data } = await apiClient.get<PaginatedResponse<ReceivableInvoiceRow>>("/receivables/", {
    params,
  });
  return data;
}

/** GET /api/receivables/summary/ */
export async function getReceivableSummary(
  params: ReceivableSummaryParams = {},
): Promise<ReceivableSummary> {
  const { data } = await apiClient.get<ReceivableSummary>("/receivables/summary/", { params });
  return data;
}

/** GET /api/receivables/customers/ */
export async function listReceivableCustomers(
  params: ReceivableCustomerListParams = {},
): Promise<PaginatedResponse<ReceivableCustomerRow>> {
  const { data } = await apiClient.get<PaginatedResponse<ReceivableCustomerRow>>(
    "/receivables/customers/",
    { params },
  );
  return data;
}

// ---------------------------------------------------------------------------
// Payable
// ---------------------------------------------------------------------------

/** GET /api/payables/ */
export async function listPayables(
  params: PayableListParams = {},
): Promise<PaginatedResponse<PayableBillRow>> {
  const { data } = await apiClient.get<PaginatedResponse<PayableBillRow>>("/payables/", {
    params,
  });
  return data;
}

/** GET /api/payables/summary/ */
export async function getPayableSummary(params: PayableSummaryParams = {}): Promise<PayableSummary> {
  const { data } = await apiClient.get<PayableSummary>("/payables/summary/", { params });
  return data;
}

/** GET /api/payables/suppliers/ */
export async function listPayableSuppliers(
  params: PayableSupplierListParams = {},
): Promise<PaginatedResponse<PayableSupplierRow>> {
  const { data } = await apiClient.get<PaginatedResponse<PayableSupplierRow>>(
    "/payables/suppliers/",
    { params },
  );
  return data;
}
