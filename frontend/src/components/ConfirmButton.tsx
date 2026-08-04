export default function ConfirmButton({
  onConfirm,
  label,
  confirmMessage,
  className,
}: {
  onConfirm: () => void;
  label: string;
  confirmMessage?: string;
  className?: string;
}) {
  function handleClick() {
    if (window.confirm(confirmMessage ?? `Bạn có chắc muốn ${label.toLowerCase()}?`)) {
      onConfirm();
    }
  }

  return (
    <button onClick={handleClick} className={className ?? "text-sm text-red-600 hover:underline"}>
      {label}
    </button>
  );
}
