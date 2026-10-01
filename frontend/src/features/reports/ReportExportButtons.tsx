import { useState } from "react";
import { Download, FileSpreadsheet, Printer } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { toApiError } from "@/services/apiClient";
import { downloadReport } from "@/services/reportService";
import type { ReportQueryParams } from "@/types/report";
import { todayIso } from "@/lib/utils";

interface ReportExportButtonsProps {
  slug: string;
  /** The applied filters (no page/page_size) — exports cover every matching row. */
  params: ReportQueryParams;
  disabled?: boolean;
}

/** PDF / CSV downloads, and Print (the same PDF, opened for the browser's print dialog). */
export function ReportExportButtons({ slug, params, disabled = false }: ReportExportButtonsProps) {
  const [busy, setBusy] = useState<"pdf" | "csv" | "print" | null>(null);

  const run = async (kind: "pdf" | "csv" | "print") => {
    setBusy(kind);
    try {
      const format = kind === "csv" ? "csv" : "pdf";
      await downloadReport(slug, format, params, `${slug}-report-${todayIso()}.${format}`, {
        open: kind === "print",
      });
    } catch (error) {
      toast.error(toApiError(error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex flex-wrap gap-2">
      <Button
        variant="outline"
        size="sm"
        disabled={disabled || busy !== null}
        onClick={() => run("print")}
      >
        <Printer className="size-4" />
        Print
      </Button>
      <Button
        variant="outline"
        size="sm"
        disabled={disabled || busy !== null}
        onClick={() => run("pdf")}
      >
        <Download className="size-4" />
        PDF
      </Button>
      <Button
        variant="outline"
        size="sm"
        disabled={disabled || busy !== null}
        onClick={() => run("csv")}
      >
        <FileSpreadsheet className="size-4" />
        CSV
      </Button>
    </div>
  );
}
