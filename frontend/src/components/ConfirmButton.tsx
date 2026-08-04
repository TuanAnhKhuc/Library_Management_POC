import type { LucideIcon } from "lucide-react";

export default function ConfirmButton({
  onConfirm,
  label,
  confirmMessage,
  className,
  icon: Icon,
}: {
  onConfirm: () => void;
  label: string;
  confirmMessage?: string;
  className?: string;
  icon?: LucideIcon;
}) {
  function handleClick() {
    if (window.confirm(confirmMessage ?? `Bạn có chắc muốn ${label.toLowerCase()}?`)) {
      onConfirm();
    }
  }

  return (
    <button
      onClick={handleClick}
      className={`inline-flex items-center gap-1 whitespace-nowrap ${className ?? "text-sm text-red-600 hover:underline"}`}
    >
      {Icon && <Icon size={14} />}
      {label}
    </button>
  );
}
