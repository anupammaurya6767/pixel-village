// src/components/AgentCard.tsx
import type { Agent } from '../store/villageStore'
import { useVillageStore } from '../store/villageStore'
 
export default function AgentCard({ agent }: { agent: Agent }) {
  const selected = useVillageStore((s) => s.selectedAgentId)
  const selectAgent = useVillageStore((s) => s.selectAgent)
  const isSel = selected === agent.id
 
  return (
    <button
      type="button"
      onClick={() => selectAgent(isSel ? null : agent.id)}
      className={`mb-2 w-full cursor-pointer rounded-2xl border p-3 text-left transition-all ${
        isSel
          ? 'border-emerald-700/35 bg-emerald-100/75 shadow-[0_0_0_1px_rgba(16,185,129,0.35)]'
          : 'border-amber-900/20 bg-white/70 hover:border-amber-900/35 hover:bg-white hover:shadow-sm'
      }`}
    >
      <div className="mb-1 flex items-center gap-2">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-amber-100 text-sm">🏡</span>
        <span className="text-sm font-semibold text-slate-800">{agent.name}</span>
        <span className="ml-auto rounded-full border border-sky-700/20 bg-sky-100 px-2 py-0.5 text-[11px] text-sky-900">
          {agent.role}
        </span>
      </div>
      <p className="line-clamp-2 text-xs text-slate-600">{agent.goal}</p>
      {agent.parent_id && (
        <p className="mt-1 text-xs text-slate-500">Spawned by: {agent.parent_id.slice(0, 8)}...</p>
      )}
    </button>
  )
}
