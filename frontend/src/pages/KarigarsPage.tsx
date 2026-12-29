import { Link } from "react-router";

import { entriesRoute } from "@/features/job-work/useJobWorkEntry";
import { JobWorkMasterList, type JobWorkListConfig } from "@/features/job-work/JobWorkMasterList";
import { karigarKeys, listKarigars, updateKarigar } from "@/services/karigarService";
import type { Karigar } from "@/types/karigar";

const config: JobWorkListConfig<Karigar> = {
  entity: "karigar",
  title: "Karigars",
  description: "Manage karigars working in your embroidery unit.",
  route: "/job-work/karigars",
  searchLabel: "Search by karigar name or mobile number",
  emptyDescription: "Add your first karigar to start managing job work assignments.",
  primary: { label: "Karigar Name", value: (karigar) => karigar.name },
  secondary: { label: "Mobile Number", value: (karigar) => karigar.mobile_number },
  productionColumns: [
    {
      label: "Current Machines",
      render: (karigar) =>
        karigar.current_assignments.length ? (
          <ul className="space-y-1">
            {karigar.current_assignments.map((assignment) => (
              <li key={assignment.id}>
                <Link
                  className="hover:underline"
                  to={`${entriesRoute}/${assignment.job_work_entry}`}
                >
                  {assignment.machine_number} · {assignment.challan_number}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          "—"
        ),
    },
    { label: "Running Jobs", render: (karigar) => karigar.running_assignment_count },
  ],
  keys: karigarKeys,
  list: listKarigars,
  updateStatus: (id, isActive) => updateKarigar(id, { is_active: isActive }),
};

export default function KarigarsPage() {
  return <JobWorkMasterList config={config} />;
}
