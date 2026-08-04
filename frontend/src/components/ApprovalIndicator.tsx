import { Clock, UserCheck } from "lucide-react";
import { Loan } from "../lib/api";
import AutoApproveBadge from "./AutoApproveBadge";

export default function ApprovalIndicator({ loan }: { loan: Loan }) {
  if (loan.status === "requested") {
    return <AutoApproveBadge autoApproveAt={loan.auto_approve_at} />;
  }
  if (loan.status !== "borrowed") return <>—</>;

  if (loan.auto_approved) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-600">
        <Clock size={12} />
        Tự động duyệt
      </span>
    );
  }
  if (loan.processed_by) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-600">
        <UserCheck size={12} />
        Duyệt bởi {loan.processed_by.display_name}
      </span>
    );
  }
  return <>—</>;
}
