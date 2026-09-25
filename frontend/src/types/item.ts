/** Mirrors apps.items.models.Item.ItemType. */
export type ItemType = "PRODUCT" | "SERVICE" | "MATERIAL";

/** Mirrors apps.items.models.ItemCategory (ItemCategoryListSerializer). */
export interface ItemCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

/** Payload accepted by POST/PUT/PATCH /api/items/categories/. */
export interface ItemCategoryPayload {
  name: string;
  description: string;
  is_active: boolean;
}

/** Mirrors apps.items.models.Unit (UnitListSerializer). */
export interface Unit {
  id: number;
  name: string;
  short_name: string;
  is_active: boolean;
}

/** Payload accepted by POST/PUT/PATCH /api/items/units/. */
export interface UnitPayload {
  name: string;
  short_name: string;
  is_active: boolean;
}

/** Row shape returned by GET /api/items/ (ItemListSerializer). */
export interface ItemListItem {
  id: number;
  name: string;
  item_code: string;
  item_type: ItemType;
  item_type_display: string;
  category: number;
  category_name: string;
  unit: number;
  unit_name: string;
  sale_price: string;
  purchase_price: string;
  gst_rate: string;
  track_inventory: boolean;
  current_stock: string;
  minimum_stock_level: string;
  is_active: boolean;
}

/** Full shape returned by GET /api/items/{id}/ (ItemDetailSerializer). */
export interface Item extends ItemListItem {
  hsn_sac: string;
  opening_stock: string;
  opening_stock_rate: string;
  /** Only meaningful once track_inventory is on — see apps.inventory. */
  opening_stock_date: string | null;
  description: string;
  created_at: string;
  updated_at: string;
}

/** Payload accepted by POST/PUT/PATCH /api/items/ (ItemCreateUpdateSerializer). */
export interface ItemPayload {
  name: string;
  item_code: string;
  item_type: ItemType;
  category: number;
  unit: number;
  hsn_sac: string;
  gst_rate: number;
  sale_price: number;
  purchase_price: number;
  track_inventory: boolean;
  opening_stock: number;
  opening_stock_rate: number;
  opening_stock_date: string | null;
  minimum_stock_level: number;
  description: string;
  is_active: boolean;
}

export interface ItemListParams {
  search?: string;
  item_type?: ItemType;
  category?: number;
  is_active?: boolean;
  track_inventory?: boolean;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export const ITEM_TYPE_LABELS: Record<ItemType, string> = {
  PRODUCT: "Product",
  SERVICE: "Service",
  MATERIAL: "Material",
};
