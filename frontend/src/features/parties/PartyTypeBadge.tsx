import { Badge } from "@/components/ui/badge";
import { PARTY_TYPE_LABELS, type PartyType } from "@/types/party";

const VARIANT_BY_TYPE: Record<PartyType, "default" | "secondary" | "outline"> = {
  CUSTOMER: "default",
  SUPPLIER: "secondary",
  BOTH: "outline",
};

export function PartyTypeBadge({ partyType }: { partyType: PartyType }) {
  return <Badge variant={VARIANT_BY_TYPE[partyType]}>{PARTY_TYPE_LABELS[partyType]}</Badge>;
}
