import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send, Sparkles } from "lucide-react";
import { apiRequest } from "@/api/client";
import type { AiConfigRow } from "@/api/types";

export function AiAssistantPage() {
  const qc = useQueryClient();
  const [provider, setProvider] = useState("gemini");
  const [modelName, setModelName] = useState("gemini-flash-lite-latest");
  const [apiKey, setApiKey] = useState("");
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<Array<{ role: "user" | "ai"; text: string }>>([]);

  const { data: cfg } = useQuery<AiConfigRow>({
    queryKey: ["erp-ai-config"],
    queryFn: () => apiRequest<AiConfigRow>("/erp/ai/config"),
  });

  useEffect(() => {
    if (cfg) {
      setProvider(cfg.provider);
      setModelName(cfg.model_name);
    }
  }, [cfg]);

  const saveCfg = useMutation({
    mutationFn: () =>
      apiRequest("/erp/ai/config", {
        method: "PUT",
        body: JSON.stringify({ provider, model_name: modelName, api_key: apiKey, is_enabled: true }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["erp-ai-config"] });
      setApiKey("");
    },
  });

  const sendChat = useMutation({
    mutationFn: (q: string) =>
      apiRequest<{ reply: string }>("/erp/ai/chat", {
        method: "POST",
        body: JSON.stringify({ prompt: q }),
      }),
    onSuccess: (res) => setMessages((prev) => [...prev, { role: "ai", text: res.reply }]),
  });

  return (
    <div className="space-y-4 max-w-4xl">
      <div>
        <h1 className="text-2xl font-extrabold flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-blue-500" /> BYOK AI Operations Assistant
        </h1>
        <p className="text-xs text-slate-500">
          Bring your own Gemini, DeepSeek, Grok, OpenAI, or Claude key (encrypted AES-256-GCM) grounded in live tenant ISP stats.
        </p>
      </div>

      <form onSubmit={(e) => { e.preventDefault(); saveCfg.mutate(); }} className="surface-card rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
        <select value={provider} onChange={(e) => setProvider(e.target.value)} className="surface-input rounded-lg px-3 py-2">
          <option value="gemini">Google Gemini (Free Tier)</option>
          <option value="deepseek">DeepSeek</option>
          <option value="grok">Grok (xAI)</option>
          <option value="openai">ChatGPT (OpenAI)</option>
          <option value="anthropic">Claude (Anthropic)</option>
        </select>
        <input value={modelName} onChange={(e) => setModelName(e.target.value)} className="surface-input rounded-lg px-3 py-2 font-mono" />
        <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={cfg?.has_api_key ? `Saved (${cfg.api_key_hint})` : "API Key (AES-256-GCM)"} className="surface-input rounded-lg px-3 py-2" />
        <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">Save AI Key</button>
      </form>

      <div className="surface-card rounded-xl p-4 space-y-3 text-xs">
        <div className="min-h-[200px] max-h-80 overflow-y-auto space-y-2">
          {messages.length === 0 ? (
            <p className="text-slate-400">Ask about active subscribers, open tickets, STK push errors, or MikroTik troubleshooting...</p>
          ) : (
            messages.map((m, idx) => (
              <div key={idx} className={`p-3 rounded-lg ${m.role === "user" ? "bg-blue-600/15 ml-12" : "bg-slate-500/10 mr-12"}`}>
                <div className="text-[10px] font-bold uppercase text-slate-400 mb-0.5">{m.role === "user" ? "You" : "BeeSync AI"}</div>
                <div>{m.text}</div>
              </div>
            ))
          )}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!prompt.trim()) return;
            const q = prompt.trim();
            setMessages((prev) => [...prev, { role: "user", text: q }]);
            setPrompt("");
            sendChat.mutate(q);
          }}
          className="flex gap-2"
        >
          <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Ask BeeSync AI..." className="flex-1 surface-input rounded-lg px-3 py-2" />
          <button type="submit" className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-blue-600 text-white font-bold">
            <Send className="w-3.5 h-3.5" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
}
