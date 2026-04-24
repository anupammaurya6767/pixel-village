// src/components/ConnectionBadge.tsx
import { useVillageStore } from '../store/villageStore'
 
export default function ConnectionBadge() {
  const connected = useVillageStore((s) => s.wsConnected)
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold uppercase tracking-[0.14em] ${
      connected
        ? 'border-emerald-700/30 bg-emerald-200/75 text-emerald-900'
        : 'animate-pulse border-rose-700/30 bg-rose-200/80 text-rose-900'
    }`}>
      <span className={`h-1.5 w-1.5 rounded-full ${connected ? 'bg-emerald-700' : 'bg-rose-700'}`} />
      {connected ? 'WS online' : 'WS reconnecting'}
    </span>
  )
}
