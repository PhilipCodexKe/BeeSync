import { Layers } from "lucide-react";

export function ComingSoonPage({ title, step }: { title: string; step: string }) {
  return (
    <div className="surface-card rounded-2xl p-10 text-center max-w-xl mx-auto mt-10">
      <div className="mx-auto h-12 w-12 rounded-xl bg-blue-600/15 text-blue-500 flex items-center justify-center mb-4">
        <Layers className="w-6 h-6" />
      </div>
      <h1 className="text-xl font-extrabold">{title}</h1>
      <p className="text-xs text-slate-400 mt-2">
        Scheduled for <span className="font-bold text-blue-500">{step}</span>. All Step 1 security
        guarantees (PostgreSQL RLS, AES-256-GCM secrets, 48-permission RBAC, and Dramatiq priority
        queues) are already wired and ready for this module.
      </p>
    </div>
  );
}
