import { Badge } from "@/components/ui/badge";
import { ITEM_TYPE_LABELS, type ItemType } from "@/types/item";

const VARIANT_BY_TYPE: Record<ItemType, "default" | "secondary" | "outline"> = {
  PRODUCT: "default",
  SERVICE: "outline",
  MATERIAL: "secondary",
};

export function ItemTypeBadge({ itemType }: { itemType: ItemType }) {
  return <Badge variant={VARIANT_BY_TYPE[itemType]}>{ITEM_TYPE_LABELS[itemType]}</Badge>;
}
