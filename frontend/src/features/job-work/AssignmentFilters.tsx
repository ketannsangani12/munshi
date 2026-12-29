import { useQuery } from "@tanstack/react-query";

import { Label } from "@/components/ui/label";
import { getKarigar, karigarKeys, listKarigars } from "@/services/karigarService";
import { getMachine, listMachines, machineKeys } from "@/services/machineService";

import { AssignmentPicker } from "./AssignmentPicker";

async function findMachines(search: string) {
  const { results } = await listMachines({ search, page: 1, page_size: 50 });
  return results.map((machine) => ({ id: machine.id, label: machine.machine_number }));
}

async function findKarigars(search: string) {
  const { results } = await listKarigars({ search, page: 1, page_size: 50 });
  return results.map((karigar) => ({
    id: karigar.id,
    label: `${karigar.name} (ID ${karigar.id})`,
  }));
}

export function AssignmentFilters({
  machine,
  karigar,
  onChange,
}: {
  machine: number;
  karigar: number;
  onChange: (field: "machine" | "karigar", value: number | null) => void;
}) {
  const selectedMachine = useQuery({
    queryKey: machineKeys.detail(machine),
    queryFn: () => getMachine(machine),
    enabled: machine > 0,
  });
  const selectedKarigar = useQuery({
    queryKey: karigarKeys.detail(karigar),
    queryFn: () => getKarigar(karigar),
    enabled: karigar > 0,
  });
  return (
    <>
      <div className="space-y-2">
        <Label htmlFor="entry_machine_filter">Machine</Label>
        <AssignmentPicker
          id="entry_machine_filter"
          label="machine"
          value={machine}
          selectedLabel={selectedMachine.data?.machine_number}
          allowClear
          onChange={(value) => onChange("machine", value || null)}
          searchSource={{ key: [...machineKeys.all, "assignment-filter"], load: findMachines }}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="entry_karigar_filter">Karigar</Label>
        <AssignmentPicker
          id="entry_karigar_filter"
          label="karigar"
          value={karigar}
          selectedLabel={
            selectedKarigar.data
              ? `${selectedKarigar.data.name} (ID ${selectedKarigar.data.id})`
              : undefined
          }
          allowClear
          onChange={(value) => onChange("karigar", value || null)}
          searchSource={{ key: [...karigarKeys.all, "assignment-filter"], load: findKarigars }}
        />
      </div>
    </>
  );
}
