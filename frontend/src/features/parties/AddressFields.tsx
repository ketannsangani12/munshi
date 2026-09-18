import {
  Controller,
  useWatch,
  type Control,
  type FieldErrors,
  type UseFormRegister,
} from "react-hook-form";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { COUNTRIES, INDIAN_STATES_AND_UTS } from "@/lib/geography";

import type { PartyFormValues } from "./party-schema";

interface AddressFieldsProps {
  control: Control<PartyFormValues>;
  register: UseFormRegister<PartyFormValues>;
  errors: FieldErrors<PartyFormValues>;
  /** Which address block this renders — drives both the field paths and the id prefix. */
  prefix: "billing" | "shipping";
}

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return <p className="text-destructive text-sm">{message}</p>;
}

/**
 * One address block (Address/Country/State/City/Pincode), used twice by
 * PartyForm for billing and shipping. State is a select only for India,
 * where the 28 states + 8 UTs are a small, fixed list worth picking from —
 * for any other country it falls back to a free-text input rather than
 * maintaining a full world province/state dataset.
 */
export function AddressFields({ control, register, errors, prefix }: AddressFieldsProps) {
  const country = useWatch({ control, name: `${prefix}.country` });
  const isIndia = country === "India" || country === "";
  const fieldErrors = errors[prefix];

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="space-y-2 sm:col-span-2">
        <Label htmlFor={`${prefix}-address`}>Address</Label>
        <Textarea id={`${prefix}-address`} rows={3} {...register(`${prefix}.address`)} />
      </div>

      <div className="space-y-2">
        <Label htmlFor={`${prefix}-country`}>Country</Label>
        <Controller
          control={control}
          name={`${prefix}.country`}
          render={({ field }) => (
            <Select value={field.value} onValueChange={field.onChange}>
              <SelectTrigger id={`${prefix}-country`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {COUNTRIES.map((name) => (
                  <SelectItem key={name} value={name}>
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        />
      </div>

      <div className="space-y-2">
        <Label htmlFor={`${prefix}-state`}>State</Label>
        {isIndia ? (
          <Controller
            control={control}
            name={`${prefix}.state`}
            render={({ field }) => (
              <Select value={field.value} onValueChange={field.onChange}>
                <SelectTrigger id={`${prefix}-state`}>
                  <SelectValue placeholder="Select a state..." />
                </SelectTrigger>
                <SelectContent>
                  {INDIAN_STATES_AND_UTS.map((name) => (
                    <SelectItem key={name} value={name}>
                      {name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          />
        ) : (
          <Input id={`${prefix}-state`} {...register(`${prefix}.state`)} />
        )}
      </div>

      <div className="space-y-2">
        <Label htmlFor={`${prefix}-city`}>City</Label>
        <Input id={`${prefix}-city`} {...register(`${prefix}.city`)} />
      </div>

      <div className="space-y-2">
        <Label htmlFor={`${prefix}-pincode`}>Pincode</Label>
        <Input
          id={`${prefix}-pincode`}
          aria-invalid={Boolean(fieldErrors?.pincode)}
          {...register(`${prefix}.pincode`)}
        />
        <FieldError message={fieldErrors?.pincode?.message} />
      </div>
    </div>
  );
}
