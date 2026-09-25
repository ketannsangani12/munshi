/** Mirrors apps.inventory.models.StockMovement.MovementType. */
export type StockMovementType =
  | "OPENING_STOCK"
  | "PURCHASE"
  | "PURCHASE_REVERSAL"
  | "SALE"
  | "SALE_REVERSAL"
  | "CREDIT_NOTE"
  | "CREDIT_NOTE_REVERSAL"
  | "DEBIT_NOTE"
  | "DEBIT_NOTE_REVERSAL"
  | "ADJUSTMENT_IN"
  | "ADJUSTMENT_OUT"
  | "ADJUSTMENT_REVERSAL";

/** Mirrors apps.inventory.models.StockMovement.ReferenceType. */
export type StockReferenceType =
  | "OPENING"
  | "PURCHASE_BILL"
  | "SALES_INVOICE"
  | "CREDIT_NOTE"
  | "DEBIT_NOTE"
  | "STOCK_ADJUSTMENT";

export type StockStatus = "OUT_OF_STOCK" | "LOW_STOCK" | "IN_STOCK";

/** Row shape returned by GET /api/inventory/ (InventoryListSerializer). */
export interface InventoryListItem {
  id: number;
  name: string;
  item_code: string;
  category_name: string;
  unit_name: string;
  current_stock: string;
  minimum_stock_level: string;
  stock_status: StockStatus;
  last_movement_date: string | null;
}

/** Shape returned by GET /api/inventory/{item_id}/ (StockDetailSerializer). */
export interface StockDetail {
  id: number;
  name: string;
  item_code: string;
  category_name: string;
  unit_name: string;
  current_stock: string;
  minimum_stock_level: string;
  stock_status: StockStatus;
  total_stock_in: string;
  total_stock_out: string;
}

/** One row of GET /api/inventory/{item_id}/movements/ (StockMovementSerializer). */
export interface StockMovementRow {
  id: number;
  movement_date: string;
  movement_type: StockMovementType;
  movement_type_display: string;
  reference_type: StockReferenceType;
  reference_type_display: string;
  reference_id: number | null;
  reference_number: string;
  quantity_change: string;
  quantity_in: string;
  quantity_out: string;
  balance: string;
  notes: string;
  created_at: string;
}

export interface InventoryListParams {
  search?: string;
  category?: number;
  stock_status?: StockStatus;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export interface StockMovementListParams {
  movement_type?: StockMovementType;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const STOCK_STATUS_LABELS: Record<StockStatus, string> = {
  OUT_OF_STOCK: "Out of Stock",
  LOW_STOCK: "Low Stock",
  IN_STOCK: "In Stock",
};

export const STOCK_MOVEMENT_TYPE_LABELS: Record<StockMovementType, string> = {
  OPENING_STOCK: "Opening Stock",
  PURCHASE: "Purchase",
  PURCHASE_REVERSAL: "Purchase Reversal",
  SALE: "Sale",
  SALE_REVERSAL: "Sale Reversal",
  CREDIT_NOTE: "Credit Note",
  CREDIT_NOTE_REVERSAL: "Credit Note Reversal",
  DEBIT_NOTE: "Debit Note",
  DEBIT_NOTE_REVERSAL: "Debit Note Reversal",
  ADJUSTMENT_IN: "Adjustment In",
  ADJUSTMENT_OUT: "Adjustment Out",
  ADJUSTMENT_REVERSAL: "Adjustment Reversal",
};

// ---------------------------------------------------------------------------
// Stock Adjustments
// ---------------------------------------------------------------------------

/** Mirrors apps.inventory.models.StockAdjustment.Status. */
export type StockAdjustmentStatus = "DRAFT" | "RECORDED" | "CANCELLED";

/** Mirrors apps.inventory.models.StockAdjustment.Reason. */
export type StockAdjustmentReason =
  | "PHYSICAL_COUNT"
  | "DAMAGED"
  | "LOST"
  | "FOUND"
  | "OPENING_CORRECTION"
  | "OTHER";

/** Mirrors apps.inventory.models.StockAdjustmentItem.AdjustmentType. */
export type StockAdjustmentLineType = "ADJUSTMENT_IN" | "ADJUSTMENT_OUT";

/** Row shape returned by GET /api/stock-adjustments/ (StockAdjustmentListSerializer). */
export interface StockAdjustmentListItem {
  id: number;
  adjustment_number: string;
  adjustment_date: string;
  reason: StockAdjustmentReason;
  reason_display: string;
  item_count: number;
  status: StockAdjustmentStatus;
  created_by_name: string;
}

/** One line, as returned within the detail (StockAdjustmentItemSerializer). */
export interface StockAdjustmentItemRow {
  id: number;
  item: number;
  item_name: string;
  item_code: string;
  unit_name: string;
  adjustment_type: StockAdjustmentLineType;
  quantity: string;
  notes: string;
  sort_order: number;
}

/** Full shape returned by GET /api/stock-adjustments/{id}/ (StockAdjustmentDetailSerializer). */
export interface StockAdjustment {
  id: number;
  adjustment_number: string;
  adjustment_date: string;
  reason: StockAdjustmentReason;
  reason_display: string;
  notes: string;
  status: StockAdjustmentStatus;
  items: StockAdjustmentItemRow[];
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** One line's input for create/update (StockAdjustmentItemInputSerializer). */
export interface StockAdjustmentItemPayload {
  item: number;
  adjustment_type: StockAdjustmentLineType;
  quantity: number;
  notes: string;
}

/** Payload accepted by POST/PUT/PATCH /api/stock-adjustments/ (StockAdjustmentCreateUpdateSerializer). */
export interface StockAdjustmentPayload {
  adjustment_date: string;
  reason: StockAdjustmentReason;
  notes: string;
  items: StockAdjustmentItemPayload[];
}

export interface StockAdjustmentListParams {
  search?: string;
  status?: StockAdjustmentStatus;
  reason?: StockAdjustmentReason;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const STOCK_ADJUSTMENT_STATUS_LABELS: Record<StockAdjustmentStatus, string> = {
  DRAFT: "Draft",
  RECORDED: "Recorded",
  CANCELLED: "Cancelled",
};

export const STOCK_ADJUSTMENT_REASON_LABELS: Record<StockAdjustmentReason, string> = {
  PHYSICAL_COUNT: "Physical Count Correction",
  DAMAGED: "Damaged Stock",
  LOST: "Lost Stock",
  FOUND: "Found Stock",
  OPENING_CORRECTION: "Opening Correction",
  OTHER: "Other",
};
