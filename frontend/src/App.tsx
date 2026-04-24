import { useEffect } from 'react'
import PhaserGame from './game/PhaserGame'
import Sidebar from './components/Sidebar'
import ConnectionBadge from './components/ConnectionBadge'
import { useVillageSocket } from './websocket/useVillageSocket'
import { useVillageStore } from './store/villageStore'
import { fetchAgents } from './api/villageApi'

export default function App() {
  const setAgents = useVillageStore(s => s.setAgents)
  const agents = useVillageStore(s => s.agents)
  const deployedApps = useVillageStore(s => s.deployedApps)

  useEffect(() => {
    fetchAgents()
      .then(remoteAgents => setAgents(remoteAgents))
      .catch(err => console.warn('Using demo agents — API unreachable.', err))
  }, [setAgents])

  useVillageSocket('ws://localhost:8080/ws')

  return (
    <div className="village-shell">
      <div className="village-canvas-frame">
        <div className="village-titlebar">
          <div className="flex items-end gap-3">
            <div>
              <p className="text-[10px] uppercase tracking-[0.3em] text-emerald-900/60 font-semibold">AI Agent Sim</p>
              <h1 className="font-title text-[2.2rem] leading-none text-amber-950">Pixel Village</h1>
            </div>
            <span className="hidden rounded-full border border-amber-900/20 bg-amber-100/70 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.2em] text-amber-900 sm:inline-flex">
              Season 01
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="rounded-full border border-emerald-700/20 bg-emerald-100/70 px-2.5 py-1 text-[10px] font-semibold text-emerald-900">
              {agents.length} agents
            </span>
            {deployedApps.length > 0 && (
              <span className="rounded-full border border-sky-700/20 bg-sky-100/70 px-2.5 py-1 text-[10px] font-semibold text-sky-900">
                {deployedApps.length} apps
              </span>
            )}
            <ConnectionBadge />
          </div>
        </div>
        <div className="village-canvas-wrap">
          <PhaserGame />
        </div>
        <div className="village-footnote">
          <span>Right-drag to pan &bull; Scroll to zoom &bull; Click homes to inspect</span>
          <span className="village-footnote-dot" />
          <span>Live updates via WebSocket when agents spawn or deploy.</span>
        </div>
      </div>
      <div className="village-sidebar-wrap">
        <Sidebar />
      </div>
    </div>
  )
}
