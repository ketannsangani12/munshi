import { z } from "zod";

import { PHONE_MAX, PHONE_RE } from "@/lib/phone";
import { createKarigar, karigarKeys, updateKarigar } from "@/services/karigarService";
import type { Karigar, KarigarPayload } from "@/types/karigar";

import { JobWorkMasterForm } from "./JobWorkMasterForm";

const fields = {
  primary: {
    name: "name",
    label: "Karigar Name (required)",
    validation: z.string().trim().min(1, "Karigar name is required.").max(150),
  },
  secondary: {
    name: "mobile_number",
    label: "Mobile Number",
    type: "tel" as const,
    validation: z
      .string()
      .trim()
      .max(PHONE_MAX)
      .refine(
        (value) =>
          value === "" ||
          (PHONE_RE.test(value) &&
            value.replace(/[^0-9]/g, "").length >= 6 &&
            !value.slice(1).includes("+")),
        "Enter a valid mobile number.",
      ),
  },
};

export function KarigarForm({ karigar }: { karigar?: Karigar }) {
  return (
    <JobWorkMasterForm
      entity="karigar"
      route="/job-work/karigars"
      fields={fields}
      keys={karigarKeys}
      record={karigar && { ...karigar, primary: karigar.name, secondary: karigar.mobile_number }}
      saveRecord={({ primary, secondary, is_active, notes }) => {
        const payload: KarigarPayload = {
          name: primary,
          mobile_number: secondary,
          is_active,
          notes,
        };
        return karigar ? updateKarigar(karigar.id, payload) : createKarigar(payload);
      }}
    />
  );
}
