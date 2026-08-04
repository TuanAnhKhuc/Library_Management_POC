import { Library } from "lucide-react";
import { ReactNode } from "react";

export default function AuthLayout({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4">
      <div className="w-full max-w-sm rounded-xl bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
            <Library size={18} />
          </div>
          <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        </div>
        {children}
      </div>
    </div>
  );
}
