import { CheckCircle2, Clock, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { VerificationStatus } from "@/types/auth";

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  if (status === "verified")
    return (
      <Badge variant="success">
        <CheckCircle2 className="size-3.5" aria-hidden="true" /> Verified
      </Badge>
    );
  if (status === "rejected")
    return (
      <Badge variant="danger">
        <XCircle className="size-3.5" aria-hidden="true" /> Not approved
      </Badge>
    );
  return (
    <Badge variant="warning">
      <Clock className="size-3.5" aria-hidden="true" /> Pending verification
    </Badge>
  );
}
