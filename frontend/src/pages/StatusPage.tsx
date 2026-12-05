import { AlertTriangle, CheckCircle2, CircleDashed, Loader2, RefreshCw, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useServicesHealth } from "@/features/system/api";
import { errorMessage } from "@/services/api";
import type { ComponentHealth, ServicesHealth } from "@/types/health";

const ROWS: { key: keyof Omit<ServicesHealth, "database_backend">; label: string; required: boolean }[] = [
  { key: "configuration", label: "Server configuration", required: true },
  { key: "database", label: "Database", required: true },
  { key: "storage", label: "File storage", required: true },
  { key: "google_oauth", label: "Google Sign-In", required: false },
  { key: "nvidia_ai", label: "AI assistance", required: false },
  { key: "email", label: "Email", required: false },
  { key: "geocoding", label: "Address lookup", required: false },
  { key: "routing", label: "Route directions", required: false },
];

function StatusBadge({ health }: { health: ComponentHealth }) {
  if (health.status === "ok")
    return (
      <Badge variant="success">
        <CheckCircle2 className="size-3.5" aria-hidden="true" /> Operational
      </Badge>
    );
  if (health.status === "not_configured")
    return (
      <Badge variant="outline">
        <CircleDashed className="size-3.5" aria-hidden="true" /> Not enabled
      </Badge>
    );
  return (
    <Badge variant="danger">
      <XCircle className="size-3.5" aria-hidden="true" /> Unavailable
    </Badge>
  );
}

export function StatusPage() {
  const { data, error, isPending, isFetching, refetch } = useServicesHealth();

  return (
    <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl font-semibold tracking-tight text-forest-950">Platform status</h1>
          <p className="mt-2 text-muted-foreground">Live status of EcoLoop's services and integrations.</p>
        </div>
        <Button variant="outline" onClick={() => refetch()} disabled={isFetching}>
          <RefreshCw className={isFetching ? "animate-spin" : undefined} aria-hidden="true" />
          Refresh
        </Button>
      </div>

      <Card className="mt-8">
        <CardHeader>
          <CardTitle>Services</CardTitle>
          <CardDescription>Optional services can be off; core workflows continue without them.</CardDescription>
        </CardHeader>
        <CardContent>
          {isPending && (
            <p className="flex items-center gap-2 py-6 text-sm text-muted-foreground" role="status">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Checking services…
            </p>
          )}

          {error && !data && (
            <div role="alert" className="flex items-start gap-3 rounded-md bg-red-50 p-4 text-sm text-red-900">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-medium">The status check failed.</p>
                <p className="mt-1">{errorMessage(error)}</p>
              </div>
            </div>
          )}

          {data && (
            <ul className="divide-y">
              {ROWS.map(({ key, label, required }) => (
                <li key={key} className="flex flex-col gap-1 py-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="font-medium">
                      {label}
                      {!required && <span className="ml-2 text-xs font-normal text-muted-foreground">optional</span>}
                    </p>
                    {data[key].detail && <p className="text-sm text-muted-foreground">{data[key].detail}</p>}
                  </div>
                  <StatusBadge health={data[key]} />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
