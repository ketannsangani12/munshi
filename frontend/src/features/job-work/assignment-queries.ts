import type { QueryClient } from "@tanstack/react-query";

import { assignmentKeys } from "@/services/jobWorkAssignmentService";
import { entryKeys } from "@/services/jobWorkEntryService";
import { karigarKeys } from "@/services/karigarService";
import { machineKeys } from "@/services/machineService";
import type { JobWorkAssignment } from "@/types/jobWorkAssignment";

export function invalidateAssignmentQueries(client: QueryClient, saved: JobWorkAssignment) {
  client.setQueryData(assignmentKeys.detail(saved.id), saved);
  void client.invalidateQueries({ queryKey: assignmentKeys.all });
  void client.invalidateQueries({ queryKey: entryKeys.all });
  void client.invalidateQueries({ queryKey: machineKeys.all });
  void client.invalidateQueries({ queryKey: karigarKeys.all });
}
