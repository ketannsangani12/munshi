import { ArrowLeft, Pencil } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { formatDateTime } from "@/lib/utils";

import { JobWorkStatusBadge } from "./JobWorkStatus";

interface JobWorkMasterDetailProps {
  title: string;
  route: string;
  primary: { label: string; value: string };
  secondary: { label: string; value: string };
  data: { id: number; is_active: boolean; notes: string; created_at: string; updated_at: string };
}

export function JobWorkMasterDetail({
  title,
  route,
  primary,
  secondary,
  data,
}: JobWorkMasterDetailProps) {
  return (
    <div className="space-y-6">
      <PageHeader
        title={`${title} Details`}
        action={
          <>
            <Button asChild variant="outline">
              <Link to={route}>
                <ArrowLeft className="size-4" />
                Back to {title}s
              </Link>
            </Button>
            <Button asChild>
              <Link to={`${route}/${data.id}/edit`}>
                <Pencil className="size-4" />
                Edit {title}
              </Link>
            </Button>
          </>
        }
      />
      <Card>
        <CardContent>
          <dl className="[&_dt]:text-muted-foreground grid gap-4 text-sm sm:grid-cols-2 [&_dd]:mt-1">
            <div className="min-w-0 break-words">
              <dt>{primary.label}</dt>
              <dd className="font-medium">{primary.value}</dd>
            </div>
            <div className="min-w-0 break-words">
              <dt>{secondary.label}</dt>
              <dd>{secondary.value || "—"}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <JobWorkStatusBadge isActive={data.is_active} />
              </dd>
            </div>
            <div className="min-w-0 sm:col-span-2">
              <dt>Notes</dt>
              <dd className="break-words whitespace-pre-wrap">{data.notes || "—"}</dd>
            </div>
            <div>
              <dt>Created date</dt>
              <dd>
                <time dateTime={data.created_at}>{formatDateTime(data.created_at)}</time>
              </dd>
            </div>
            <div>
              <dt>Updated date</dt>
              <dd>
                <time dateTime={data.updated_at}>{formatDateTime(data.updated_at)}</time>
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>
    </div>
  );
}
