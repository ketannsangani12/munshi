import { useQuery, type QueryKey } from "@tanstack/react-query";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";

export interface AssignmentOption {
  id: number;
  label: string;
}

interface AssignmentPickerProps {
  id: string;
  value: number;
  onChange: (id: number) => void;
  label: string;
  selectedLabel?: string;
  options?: AssignmentOption[];
  loading?: boolean;
  error?: boolean;
  searchSource?: { key: QueryKey; load: (text: string) => Promise<AssignmentOption[]> };
  allowClear?: boolean;
  invalid?: boolean;
}

export function AssignmentPicker({
  id,
  value,
  onChange,
  label,
  selectedLabel,
  options = [],
  loading,
  error,
  searchSource,
  allowClear,
  invalid,
}: AssignmentPickerProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const term = useDebouncedValue(search.trim(), 300);
  const results = useQuery({
    queryKey: [...(searchSource?.key ?? ["job-work", "assignee-picker"]), term],
    queryFn: () => searchSource?.load(term) ?? Promise.resolve([]),
    enabled: open && Boolean(searchSource),
  });
  const visible = searchSource
    ? (results.data ?? [])
    : options.filter((option) => option.label.toLowerCase().includes(search.trim().toLowerCase()));
  const match = [...options, ...visible].find((option) => option.id === value);
  const isLoading = loading || (searchSource && results.isPending);
  const isError = error || (searchSource && results.isError);

  function select(option: number) {
    onChange(option);
    setOpen(false);
    setSearch("");
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-invalid={invalid}
          aria-describedby={invalid ? `${id}_error` : undefined}
          className="w-full justify-between font-normal"
        >
          <span className="truncate">
            {match?.label ?? selectedLabel ?? (allowClear ? `All ${label}s` : `Select a ${label}…`)}
          </span>
          <ChevronsUpDown className="text-muted-foreground size-4 shrink-0" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-(--radix-popover-trigger-width) p-2">
        <Input
          aria-label={`Search ${label}s`}
          placeholder={`Search ${label}s…`}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className="mt-2 max-h-52 overflow-y-auto">
          {allowClear && (
            <Button
              type="button"
              variant="ghost"
              className="w-full justify-start"
              onClick={() => select(0)}
            >
              All {label}s
            </Button>
          )}
          {isLoading ? (
            <p className="text-muted-foreground flex items-center gap-2 p-2 text-sm">
              <Loader2 className="size-4 animate-spin" />
              Loading…
            </p>
          ) : isError ? (
            <p role="alert" className="text-destructive p-2 text-sm">
              Could not load {label}s.
            </p>
          ) : visible.length === 0 ? (
            <p className="text-muted-foreground p-2 text-sm">No {label}s found.</p>
          ) : (
            visible.map((option) => (
              <button
                key={option.id}
                type="button"
                onClick={() => select(option.id)}
                className="hover:bg-accent flex w-full items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-left text-sm"
              >
                <span className="truncate">{option.label}</span>
                {option.id === value && <Check className="size-4 shrink-0" />}
              </button>
            ))
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
