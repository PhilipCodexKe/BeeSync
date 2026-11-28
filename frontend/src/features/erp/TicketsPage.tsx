import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LifeBuoy, Plus } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { TicketRow } from "@/api/types";

export function TicketsPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [priority, setPriority] = useState("medium");
  const [department, setDepartment] = useState("technical");

  const { data: tickets = [] } = useQuery<TicketRow[]>({
    queryKey: ["erp-tickets", statusFilter],
    queryFn: () => apiRequest<TicketRow[]>(`/erp/tickets?status=${statusFilter}`),
  });

  const createTicket = useMutation({
    mutationFn: () =>
      apiRequest("/erp/tickets", {
        method: "POST",
        body: JSON.stringify({ subject, message, priority, department }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["erp-tickets"] });
      setSubject("");
      setMessage("");
    },
  });

  const replyTicket = useMutation({
    mutationFn: ({ id, reply, status }: { id: string; reply: string; status: string }) =>
      apiRequest(`/erp/tickets/${id}/reply`, {
        method: "POST",
        body: JSON.stringify({ reply, status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["erp-tickets"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <LifeBuoy className="w-6 h-6 text-blue-500" /> Support Tickets
        </h1>
        <div className="flex gap-1.5 text-xs font-bold">
          {["", "open", "in_progress", "resolved", "closed"].map((st) => (
            <button key={st} onClick={() => setStatusFilter(st)} className={`px-3 py-1.5 rounded-lg uppercase ${statusFilter === st ? "bg-blue-600 text-white" : "surface-card"}`}>
              {st || "All"}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={(e) => { e.preventDefault(); createTicket.mutate(); }} className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
        <input required value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Ticket Subject *" className="sm:col-span-2 surface-input rounded-lg px-3 py-2" />
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="surface-input rounded-lg px-3 py-2">
          <option value="low">Low Priority</option>
          <option value="medium">Medium Priority</option>
          <option value="high">High Priority</option>
        </select>
        <select value={department} onChange={(e) => setDepartment(e.target.value)} className="surface-input rounded-lg px-3 py-2">
          <option value="technical">Technical Team</option>
          <option value="support">Support Team</option>
          <option value="sales">Sales Team</option>
        </select>
        <textarea required rows={2} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Describe issue..." className="sm:col-span-3 surface-input rounded-lg px-3 py-2" />
        <button type="submit" className="inline-flex items-center justify-center gap-1 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
          <Plus className="w-4 h-4" /> Create Ticket
        </button>
      </form>

      <div className="space-y-2.5 text-xs">
        {tickets.map((t) => (
          <div key={t.id} className="surface-card rounded-xl p-4 space-y-2">
            <div className="flex justify-between items-start">
              <div>
                <span className="font-mono font-bold text-blue-500">{t.ticket_no}</span> — <strong className="text-sm">{t.subject}</strong>
                <div className="text-[11px] text-slate-400">{t.customer_username} • {t.department} • Priority: {t.priority}</div>
              </div>
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded-full uppercase font-bold text-[10px] bg-blue-500/15 text-blue-500">{t.status}</span>
                <button
                  onClick={() => {
                    const r = window.prompt("Reply to ticket:", "Resolved on router.");
                    if (r) replyTicket.mutate({ id: t.id, reply: r, status: "resolved" });
                  }}
                  className="px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-500 font-bold"
                >
                  Reply &amp; Resolve
                </button>
              </div>
            </div>
            <p className="text-slate-400">{t.message}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
