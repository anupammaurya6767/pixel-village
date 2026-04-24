import { useState, useEffect } from 'react'
import { useVillageStore } from '../store/villageStore'
import type { DeployedApp } from '../store/villageStore'
import AgentCard from './AgentCard'
import { createAgent, fetchDeployedApps, searchIdeas, fetchHealingEvents, fetchHealingStatus, triggerHealing, fetchEvolutionStats, fetchTaskOutcomes, fetchSkills, triggerMetaAgent, fetchSelfPlayStats, fetchSelfPlayRounds, triggerSelfPlay, fetchSpawnTree, chatWithAgent, fetchCostEstimate } from '../api/villageApi'
import type { IdeaResult, HealingEvent, HealingStatus, EvolutionStats, TaskOutcome, SkillInfo, SelfPlayStats, SelfPlayRound, SpawnTreeEvent, ChatResponse, CostEstimate } from '../api/villageApi'

export default function Sidebar() {
  const agents = useVillageStore(s => s.agents)
  const selectedId = useVillageStore(s => s.selectedAgentId)
  const addAgent = useVillageStore(s => s.addAgent)
  const deployedApps = useVillageStore(s => s.deployedApps)
  const setDeployedApps = useVillageStore(s => s.setDeployedApps)
  const selected = agents.find(a => a.id === selectedId)

  const [name, setName] = useState('')
  const [role, setRole] = useState('')
  const [goal, setGoal] = useState('')
  const [loading, setLoading] = useState(false)
  const [tab, setTab] = useState<'agents' | 'spawn' | 'apps' | 'ideas' | 'healing' | 'evolution'>('agents')
  const [ideaQuery, setIdeaQuery] = useState('')
  const [ideaResults, setIdeaResults] = useState<IdeaResult[]>([])
  const [ideaLoading, setIdeaLoading] = useState(false)
  const [healingEvents, setHealingEvents] = useState<HealingEvent[]>([])
  const [healingStatus, setHealingStatus] = useState<HealingStatus | null>(null)
  const [healingLoading, setHealingLoading] = useState(false)
  const [evoStats, setEvoStats] = useState<EvolutionStats | null>(null)
  const [taskOutcomes, setTaskOutcomes] = useState<TaskOutcome[]>([])
  const [skills, setSkills] = useState<SkillInfo[]>([])
  const [evoLoading, setEvoLoading] = useState(false)
  const [metaLoading, setMetaLoading] = useState(false)
  const [spStats, setSpStats] = useState<SelfPlayStats | null>(null)
  const [spRounds, setSpRounds] = useState<SelfPlayRound[]>([])
  const [spLoading, setSpLoading] = useState(false)
  const [spawnTree, setSpawnTree] = useState<SpawnTreeEvent[]>([])
  const [treeLoading, setTreeLoading] = useState(false)
  const [chatMsg, setChatMsg] = useState('')
  const [chatHistory, setChatHistory] = useState<{ role: 'user' | 'agent'; text: string; tools?: string[] }[]>([])
  const [chatLoading, setChatLoading] = useState(false)
  const [costEstimate, setCostEstimate] = useState<CostEstimate | null>(null)

  useEffect(() => {
    fetchDeployedApps().then(setDeployedApps).catch(() => {})
  }, [setDeployedApps])

  useEffect(() => {
    if (tab !== 'healing') return
    setHealingLoading(true)
    Promise.all([fetchHealingEvents(), fetchHealingStatus()])
      .then(([events, status]) => { setHealingEvents(events); setHealingStatus(status) })
      .catch(() => {})
      .finally(() => setHealingLoading(false))
  }, [tab])

  useEffect(() => {
    if (tab !== 'apps') return
    fetchCostEstimate().then(setCostEstimate).catch(() => {})
  }, [tab])

  useEffect(() => {
    if (tab !== 'spawn') return
    setTreeLoading(true)
    fetchSpawnTree()
      .then(setSpawnTree)
      .catch(() => {})
      .finally(() => setTreeLoading(false))
  }, [tab])

  useEffect(() => {
    if (tab !== 'evolution') return
    setEvoLoading(true)
    Promise.all([fetchEvolutionStats(), fetchTaskOutcomes(), fetchSkills(), fetchSelfPlayStats(), fetchSelfPlayRounds()])
      .then(([stats, outcomes, sk, sp, rounds]) => {
        setEvoStats(stats); setTaskOutcomes(outcomes); setSkills(sk)
        setSpStats(sp); setSpRounds(rounds)
      })
      .catch(() => {})
      .finally(() => setEvoLoading(false))
  }, [tab])

  async function handleSpawn() {
    if (!name || !role || !goal) return
    setLoading(true)
    try {
      const agent = await createAgent(name.trim(), role.trim(), goal.trim())
      addAgent(agent)
      setName(''); setRole(''); setGoal('')
      setTab('agents')
    } finally { setLoading(false) }
  }

  async function handleChat() {
    if (!chatMsg.trim() || !selectedId) return
    const msg = chatMsg.trim()
    setChatMsg('')
    setChatHistory(h => [...h, { role: 'user', text: msg }])
    setChatLoading(true)
    try {
      const res = await chatWithAgent(selectedId, msg)
      const tools = res.tool_calls?.map(tc => tc.tool) || []
      setChatHistory(h => [...h, { role: 'agent', text: res.response, tools }])
    } catch {
      setChatHistory(h => [...h, { role: 'agent', text: '(error — agent unreachable)' }])
    } finally { setChatLoading(false) }
  }

  async function handleIdeaSearch() {
    if (!ideaQuery.trim()) return
    setIdeaLoading(true)
    try {
      const results = await searchIdeas(ideaQuery.trim())
      setIdeaResults(results)
    } catch { setIdeaResults([]) }
    finally { setIdeaLoading(false) }
  }

  const activeHealings = healingStatus?.active_healings ?? 0
  const tabs = [
    { key: 'agents' as const, label: `Agents (${agents.length})` },
    { key: 'apps' as const, label: `Apps (${deployedApps.length})` },
    { key: 'healing' as const, label: `Heal${activeHealings ? ` (${activeHealings})` : ''}` },
    { key: 'ideas' as const, label: 'Ideas' },
    { key: 'spawn' as const, label: `Tree (${spawnTree.length})` },
    { key: 'evolution' as const, label: `Evo${evoStats ? ` (${evoStats.total_skills})` : ''}` },
  ]

  return (
    <div className="flex h-full flex-col text-slate-800">
      <div className="border-b border-amber-900/15 bg-amber-50/80 px-4 py-4">
        <div className="flex items-center gap-2">
          <span className="text-2xl">🏘️</span>
          <div>
            <h2 className="font-title text-[2.1rem] leading-none text-amber-900">Village Console</h2>
            <p className="mt-0.5 text-[10px] uppercase tracking-[0.17em] text-amber-800/70">Manage agents, apps & spawns</p>
          </div>
        </div>

        <div className="mt-3 grid grid-cols-3 gap-2">
          <StatBox label="Agents" value={agents.length} />
          <StatBox label="Apps" value={deployedApps.length} />
          <StatBox label="Selected" value={selected ? selected.name : '—'} small />
        </div>
      </div>

      <div className="grid grid-cols-6 border-b border-amber-900/15 bg-amber-50/60 px-1 py-1.5">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`rounded-lg py-1.5 text-xs font-semibold transition ${
              tab === t.key
                ? 'bg-emerald-700/12 text-emerald-900 shadow-[0_0_0_1px_rgba(16,185,129,0.35)]'
                : 'text-amber-900/60 hover:bg-amber-200/50 hover:text-amber-900'
            }`}
          >{t.label}</button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-3 pt-3">
        {tab === 'agents' && (
          <>
            {selected && (
              <div className="mb-3 rounded-2xl border border-emerald-700/20 bg-emerald-100/55 p-3 shadow-sm">
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-xl">🏠</span>
                  <div>
                    <p className="font-bold text-emerald-900">{selected.name}</p>
                    <p className="text-[10px] text-emerald-900/70 uppercase tracking-wider">{selected.role}</p>
                  </div>
                </div>
                <p className="mb-1 text-xs text-slate-700"><b>Goal:</b> {selected.goal || 'No goal set'}</p>
                <p className="text-[10px] text-slate-400 font-mono mb-2">ID: {selected.id.slice(0, 16)}...</p>

                <div className="border-t border-emerald-700/15 pt-2">
                  <p className="text-[10px] uppercase tracking-wider text-emerald-900/70 mb-1.5">Chat</p>
                  <div className="max-h-40 overflow-y-auto space-y-1 mb-2">
                    {chatHistory.length === 0 && (
                      <p className="text-[10px] text-emerald-900/40 italic">Send a message to talk to this agent...</p>
                    )}
                    {chatHistory.map((m, i) => (
                      <div key={i} className={`text-xs p-1.5 rounded-lg ${m.role === 'user' ? 'bg-emerald-200/60 text-emerald-900' : 'bg-white/70 text-slate-700'}`}>
                        <span className="font-semibold text-[10px]">{m.role === 'user' ? 'You' : selected.name}: </span>
                        <span className="line-clamp-3">{m.text}</span>
                        {m.tools && m.tools.length > 0 && (
                          <div className="mt-0.5 flex flex-wrap gap-1">
                            {m.tools.map((t, j) => (
                              <span key={j} className="rounded bg-emerald-100 px-1 py-0.5 text-[9px] text-emerald-700">{t}</span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      value={chatMsg}
                      onChange={e => setChatMsg(e.target.value)}
                      onKeyDown={e => e.key === 'Enter' && handleChat()}
                      placeholder="Message agent..."
                      className="flex-1 rounded-lg border border-emerald-700/20 bg-white/90 px-2 py-1.5 text-xs text-slate-800 placeholder-emerald-900/30 outline-none focus:border-emerald-500"
                    />
                    <button
                      onClick={handleChat}
                      disabled={chatLoading || !chatMsg.trim()}
                      className="rounded-lg bg-emerald-600 px-2.5 py-1.5 text-[10px] font-semibold text-white hover:bg-emerald-700 transition disabled:bg-slate-400"
                    >{chatLoading ? '...' : 'Send'}</button>
                  </div>
                </div>
              </div>
            )}
            {agents.length === 0
              ? <p className="mt-8 text-center text-sm text-amber-900/50">No agents yet. Open Spawn tab.</p>
              : agents.map(a => <AgentCard key={a.id} agent={a} />)
            }
          </>
        )}

        {tab === 'apps' && (
          <>
            {costEstimate && (
              <div className="mb-3 rounded-2xl border border-amber-700/20 bg-amber-50/60 p-3 shadow-sm">
                <p className="text-[10px] uppercase tracking-wider text-amber-900/70 mb-1.5">Cost Governance</p>
                <div className="grid grid-cols-3 gap-2 mb-1.5">
                  <StatBox label="Idle" value={`$${costEstimate.idle_monthly_usd}`} small />
                  <StatBox label="/Active Hr" value={`$${costEstimate.per_active_hour_usd}`} small />
                  <StatBox label="Max/Mo" value={`$${costEstimate.max_monthly_usd}`} small />
                </div>
                <p className="text-[10px] text-slate-500">{costEstimate.specs}</p>
                <p className="text-[10px] text-slate-400 italic">{costEstimate.note}</p>
              </div>
            )}
            {deployedApps.length === 0
              ? <p className="mt-8 text-center text-sm text-amber-900/50">No deployed apps yet.</p>
              : deployedApps.map(app => <AppCard key={app.app_name} app={app} agents={agents} />)
            }
          </>
        )}

        {tab === 'ideas' && (
          <div className="space-y-3">
            <div className="flex gap-2">
              <input
                value={ideaQuery}
                onChange={e => setIdeaQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleIdeaSearch()}
                placeholder="Search agent ideas & conversations..."
                className="flex-1 rounded-xl border border-purple-900/20 bg-white/90 px-3 py-2 text-sm text-slate-800 placeholder-purple-900/30 outline-none transition focus:border-purple-500 focus:ring-2 focus:ring-purple-500/15"
              />
              <button
                onClick={handleIdeaSearch}
                disabled={ideaLoading || !ideaQuery.trim()}
                className="rounded-xl bg-purple-600 px-3 py-2 text-xs font-semibold text-white hover:bg-purple-700 transition disabled:bg-slate-400"
              >
                {ideaLoading ? '...' : 'Search'}
              </button>
            </div>
            {ideaResults.length === 0 && !ideaLoading && (
              <p className="mt-4 text-center text-sm text-purple-900/50">
                {ideaQuery ? 'No results found.' : 'Search across all agent conversations and memories.'}
              </p>
            )}
            {ideaResults.map(idea => (
              <IdeaCard key={idea.id} idea={idea} />
            ))}
          </div>
        )}

        {tab === 'healing' && (
          <div className="space-y-3">
            {healingLoading ? (
              <p className="mt-4 text-center text-sm text-rose-900/50">Loading...</p>
            ) : (
              <>
                {healingStatus && (
                  <div className="grid grid-cols-3 gap-2">
                    <StatBox label="Resolved" value={healingStatus.resolved} />
                    <StatBox label="Failed" value={healingStatus.failed} />
                    <StatBox label="Rate" value={`${healingStatus.success_rate}%`} small />
                  </div>
                )}
                {healingEvents.length === 0
                  ? <p className="mt-4 text-center text-sm text-rose-900/50">No healing events yet. The watchdog monitors all deployed apps.</p>
                  : healingEvents.map(ev => <HealingCard key={ev.id} event={ev} />)
                }
              </>
            )}
          </div>
        )}

        {tab === 'evolution' && (
          <div className="space-y-3">
            {evoLoading ? (
              <p className="mt-4 text-center text-sm text-indigo-900/50">Loading...</p>
            ) : (
              <>
                {evoStats && (
                  <div className="grid grid-cols-3 gap-2">
                    <StatBox label="Success" value={`${evoStats.success_rate}%`} small />
                    <StatBox label="Skills" value={evoStats.total_skills} />
                    <StatBox label="Rewrites" value={evoStats.meta_agent_rewrites} />
                  </div>
                )}
                <div className="rounded-2xl border border-indigo-700/20 bg-indigo-50/60 p-3 shadow-sm">
                  <p className="text-[10px] uppercase tracking-wider text-indigo-900/70 mb-2">Meta-Agent</p>
                  <p className="text-xs text-slate-600 mb-2">Trigger prompt rewrite for an agent based on its reflections.</p>
                  <div className="flex flex-wrap gap-1.5">
                    {agents.map(a => (
                      <button
                        key={a.id}
                        onClick={async () => {
                          setMetaLoading(true)
                          try {
                            const res = await triggerMetaAgent(a.id)
                            alert(`Prompt v${res.version}: ${res.change_summary}`)
                            const [stats, outcomes, sk] = await Promise.all([fetchEvolutionStats(), fetchTaskOutcomes(), fetchSkills()])
                            setEvoStats(stats); setTaskOutcomes(outcomes); setSkills(sk)
                          } catch (e: any) { alert(e?.response?.data?.detail || 'Failed') }
                          finally { setMetaLoading(false) }
                        }}
                        disabled={metaLoading}
                        className="rounded-lg bg-indigo-600 px-2 py-1 text-[10px] font-semibold text-white hover:bg-indigo-700 transition disabled:bg-slate-400"
                      >{a.name}</button>
                    ))}
                  </div>
                </div>
                <div className="rounded-2xl border border-violet-700/20 bg-violet-50/60 p-3 shadow-sm">
                  <p className="text-[10px] uppercase tracking-wider text-violet-900/70 mb-2">Self-Play Arena</p>
                  {spStats && (
                    <div className="grid grid-cols-3 gap-2 mb-2">
                      <StatBox label="Rounds" value={spStats.total_rounds} />
                      <StatBox label="Pass" value={`${spStats.pass_rate}%`} small />
                      <StatBox label="Avg Score" value={spStats.avg_score.toFixed(2)} small />
                    </div>
                  )}
                  <p className="text-xs text-slate-600 mb-2">Trigger a Proposer/Solver/Judge self-play round.</p>
                  <div className="flex flex-wrap gap-1.5">
                    {agents.map(a => (
                      <button
                        key={a.id}
                        onClick={async () => {
                          setSpLoading(true)
                          try {
                            await triggerSelfPlay(a.id)
                            const [sp, rounds] = await Promise.all([fetchSelfPlayStats(), fetchSelfPlayRounds()])
                            setSpStats(sp); setSpRounds(rounds)
                          } catch (e: any) { alert(e?.response?.data?.detail || 'Self-play failed') }
                          finally { setSpLoading(false) }
                        }}
                        disabled={spLoading}
                        className="rounded-lg bg-violet-600 px-2 py-1 text-[10px] font-semibold text-white hover:bg-violet-700 transition disabled:bg-slate-400"
                      >{a.name}</button>
                    ))}
                  </div>
                  {spRounds.length > 0 && (
                    <div className="mt-2">
                      <p className="text-[10px] uppercase tracking-wider text-violet-900/70 mb-1">Recent Rounds</p>
                      {spRounds.map(r => <SelfPlayCard key={r.id} round={r} />)}
                    </div>
                  )}
                </div>
                {skills.length > 0 && (
                  <div>
                    <p className="text-[10px] uppercase tracking-wider text-indigo-900/70 mb-1.5">Skills Library</p>
                    {skills.map(sk => <SkillCard key={sk.id} skill={sk} />)}
                  </div>
                )}
                {taskOutcomes.length === 0
                  ? <p className="mt-2 text-center text-sm text-indigo-900/50">No task outcomes yet.</p>
                  : (
                    <div>
                      <p className="text-[10px] uppercase tracking-wider text-indigo-900/70 mb-1.5">Recent Outcomes</p>
                      {taskOutcomes.map(o => <OutcomeCard key={o.id} outcome={o} />)}
                    </div>
                  )
                }
              </>
            )}
          </div>
        )}

        {tab === 'spawn' && (
          <div className="space-y-3">
            <div className="rounded-2xl border border-amber-900/15 bg-amber-50/70 p-3 shadow-sm">
              <p className="text-[10px] uppercase tracking-wider text-amber-900/70 mb-2">Spawn New Agent</p>
              {[
                { label: 'Name', v: name, s: setName, ph: 'e.g. Eve' },
                { label: 'Role', v: role, s: setRole, ph: 'e.g. Researcher' },
                { label: 'Goal', v: goal, s: setGoal, ph: 'e.g. Deploy a wiki' },
              ].map(f => (
                <div key={f.label} className="mb-2">
                  <label className="mb-1 block text-[10px] uppercase tracking-wider text-amber-900/70">{f.label}</label>
                  <input
                    value={f.v}
                    onChange={e => f.s(e.target.value)}
                    placeholder={f.ph}
                    className="w-full rounded-xl border border-amber-900/20 bg-white/90 px-3 py-2 text-sm text-slate-800 placeholder-amber-900/30 outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/15"
                  />
                </div>
              ))}
              <button
                onClick={handleSpawn}
                disabled={loading || !name.trim() || !role.trim() || !goal.trim()}
                className="w-full rounded-xl bg-gradient-to-r from-emerald-600 to-emerald-500 py-2.5 text-sm font-semibold text-white shadow-[0_8px_18px_rgba(5,150,105,0.28)] transition hover:brightness-105 disabled:cursor-not-allowed disabled:bg-slate-400 disabled:text-slate-100 disabled:shadow-none"
              >
                {loading ? 'Spawning...' : 'Spawn Villager'}
              </button>
            </div>

            <div className="rounded-2xl border border-teal-700/20 bg-teal-50/60 p-3 shadow-sm">
              <p className="text-[10px] uppercase tracking-wider text-teal-900/70 mb-2">Spawn Tree</p>
              {treeLoading ? (
                <p className="text-xs text-teal-900/50">Loading...</p>
              ) : spawnTree.length === 0 ? (
                <p className="text-xs text-teal-900/50">No spawn events yet. Agents spawn children when they need help.</p>
              ) : (
                <div className="space-y-1.5">
                  {spawnTree.map((ev, i) => {
                    const parentAgent = agents.find(a => a.id === ev.parent_id)
                    return (
                      <div key={i} className="rounded-xl border border-teal-700/15 bg-white/70 p-2">
                        <div className="flex items-center gap-1.5 text-xs">
                          <span className="text-teal-600">{parentAgent?.name || ev.parent_id?.slice(0, 8) || 'root'}</span>
                          <span className="text-teal-400">→</span>
                          <span className="font-semibold text-teal-900">{ev.child_name}</span>
                        </div>
                        {ev.reason && (
                          <p className="mt-0.5 text-[10px] text-slate-500 line-clamp-2">{ev.reason}</p>
                        )}
                        <p className="mt-0.5 text-[9px] text-slate-400">
                          {new Date(ev.spawned_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        </p>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function StatBox({ label, value, small }: { label: string; value: string | number; small?: boolean }) {
  return (
    <div className="rounded-xl border border-amber-900/12 bg-white/70 px-2.5 py-2">
      <p className="text-[9px] uppercase tracking-[0.16em] text-amber-800/60">{label}</p>
      <p className={`mt-0.5 font-semibold text-amber-950 ${small ? 'text-xs truncate' : 'text-lg'}`}>{value}</p>
    </div>
  )
}

function IdeaCard({ idea }: { idea: IdeaResult }) {
  const score = Math.round(idea.similarity * 100)
  const date = new Date(idea.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  return (
    <div className="rounded-2xl border border-purple-700/20 bg-purple-50/60 p-3 shadow-sm">
      <div className="flex items-center gap-2 mb-1.5">
        <span className="text-sm">💡</span>
        <span className="text-xs font-semibold text-purple-900">{idea.agent_name}</span>
        <span className="ml-auto rounded-full bg-purple-100 border border-purple-700/20 px-2 py-0.5 text-[10px] text-purple-800">
          {score}% match
        </span>
      </div>
      <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-wrap line-clamp-6">{idea.content}</p>
      <div className="mt-2 flex items-center gap-2">
        <span className="text-[10px] text-slate-400">{date}</span>
        <span className="rounded-full bg-purple-100/80 px-1.5 py-0.5 text-[9px] text-purple-700">{idea.type}</span>
      </div>
    </div>
  )
}

const HEALING_STATUS_COLORS: Record<string, string> = {
  detected: 'bg-red-100 text-red-800 border-red-700/20',
  analyzing: 'bg-amber-100 text-amber-800 border-amber-700/20',
  repairing: 'bg-blue-100 text-blue-800 border-blue-700/20',
  judging: 'bg-purple-100 text-purple-800 border-purple-700/20',
  deploying: 'bg-cyan-100 text-cyan-800 border-cyan-700/20',
  resolved: 'bg-emerald-100 text-emerald-800 border-emerald-700/20',
  failed: 'bg-slate-100 text-slate-600 border-slate-700/20',
}

function HealingCard({ event }: { event: HealingEvent }) {
  const date = new Date(event.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  const statusColor = HEALING_STATUS_COLORS[event.status] || 'bg-slate-100 text-slate-600'
  const confidence = event.judge_verdict?.confidence
  return (
    <div className="rounded-2xl border border-rose-700/20 bg-rose-50/60 p-3 shadow-sm">
      <div className="flex items-center gap-2 mb-1.5">
        <span className="text-sm">{event.status === 'resolved' ? '✅' : event.status === 'failed' ? '❌' : '\U0001F6E0️'}</span>
        <span className="text-xs font-semibold text-rose-900">{event.app_name}</span>
        <span className={`ml-auto rounded-full border px-2 py-0.5 text-[10px] ${statusColor}`}>
          {event.status}
        </span>
      </div>
      <p className="text-[10px] text-slate-500 mb-1">{event.error_type} — attempt {event.repair_attempts}/3</p>
      <p className="text-xs text-slate-700 leading-relaxed line-clamp-2">{event.error_detail}</p>
      <div className="mt-2 flex items-center gap-2">
        <span className="text-[10px] text-slate-400">{date}</span>
        {confidence != null && (
          <span className="rounded-full bg-purple-100/80 px-1.5 py-0.5 text-[9px] text-purple-700">
            {Math.round(confidence * 100)}% confidence
          </span>
        )}
      </div>
    </div>
  )
}

function SkillCard({ skill }: { skill: SkillInfo }) {
  return (
    <div className="mb-2 rounded-2xl border border-indigo-700/20 bg-indigo-50/60 p-3 shadow-sm">
      <div className="flex items-center gap-2 mb-1">
        <span className="text-sm">&#x2699;&#xFE0F;</span>
        <span className="text-xs font-semibold text-indigo-900">{skill.name}</span>
        <span className="ml-auto rounded-full bg-indigo-100 border border-indigo-700/20 px-2 py-0.5 text-[10px] text-indigo-800">
          {skill.success_count}x used
        </span>
      </div>
      <p className="text-xs text-slate-700 leading-relaxed line-clamp-2">{skill.description}</p>
      <span className="mt-1 inline-block rounded-full bg-indigo-100/80 px-1.5 py-0.5 text-[9px] text-indigo-700">{skill.task_type}</span>
    </div>
  )
}

function OutcomeCard({ outcome }: { outcome: TaskOutcome }) {
  const date = new Date(outcome.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  return (
    <div className={`mb-2 rounded-2xl border p-3 shadow-sm ${outcome.success ? 'border-emerald-700/20 bg-emerald-50/60' : 'border-red-700/20 bg-red-50/60'}`}>
      <div className="flex items-center gap-2 mb-1">
        <span className="text-sm">{outcome.success ? '✅' : '❌'}</span>
        <span className="text-xs font-semibold text-slate-800">{outcome.agent_name}</span>
        {outcome.duration_seconds != null && (
          <span className="ml-auto text-[10px] text-slate-500">{outcome.duration_seconds}s</span>
        )}
      </div>
      <p className="text-xs text-slate-700 leading-relaxed line-clamp-2">{outcome.task}</p>
      {outcome.reflection?.lesson_learned && (
        <p className="mt-1 text-[10px] text-indigo-700 italic line-clamp-2">{outcome.reflection.lesson_learned}</p>
      )}
      <div className="mt-1.5 flex items-center gap-2">
        <span className="text-[10px] text-slate-400">{date}</span>
        <span className="rounded-full bg-slate-100/80 px-1.5 py-0.5 text-[9px] text-slate-600">{outcome.tool_calls_count} tools</span>
      </div>
    </div>
  )
}

function SelfPlayCard({ round: r }: { round: SelfPlayRound }) {
  const date = new Date(r.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  return (
    <div className={`mb-2 rounded-2xl border p-3 shadow-sm ${r.passed ? 'border-emerald-700/20 bg-emerald-50/60' : 'border-red-700/20 bg-red-50/60'}`}>
      <div className="flex items-center gap-2 mb-1">
        <span className="text-sm">{r.passed ? '✅' : '❌'}</span>
        <span className="text-xs font-semibold text-slate-800">{r.agent_name}</span>
        <span className="ml-auto text-[10px] text-slate-500">
          D{r.difficulty} &middot; {(r.score * 100).toFixed(0)}% &middot; {r.duration_seconds}s
        </span>
      </div>
      <p className="text-xs text-slate-700 leading-relaxed line-clamp-2">{r.task}</p>
      {r.judge_reasoning && (
        <p className="mt-1 text-[10px] text-indigo-700 italic line-clamp-2">{r.judge_reasoning}</p>
      )}
      {r.improvement_hint && (
        <p className="mt-0.5 text-[10px] text-amber-700 line-clamp-1">Hint: {r.improvement_hint}</p>
      )}
      <span className="mt-1 inline-block text-[10px] text-slate-400">{date}</span>
    </div>
  )
}

function AppCard({ app, agents }: { app: DeployedApp; agents: { id: string; name: string }[] }) {
  const agent = agents.find(a => a.id === app.agent_id)
  return (
    <div className="mb-2 rounded-2xl border border-sky-700/20 bg-sky-50/60 p-3 shadow-sm">
      <div className="flex items-center gap-2 mb-1">
        <span className="text-lg">🏢</span>
        <span className="text-sm font-semibold text-sky-900">{app.app_name}</span>
        <span className="ml-auto rounded-full bg-sky-100 border border-sky-700/20 px-2 py-0.5 text-[10px] text-sky-800">
          {app.language}
        </span>
      </div>
      {app.description && <p className="text-xs text-slate-600 mb-1">{app.description}</p>}
      <div className="flex items-center justify-between">
        <p className="text-[10px] text-slate-400">{agent ? `by ${agent.name}` : app.agent_id.slice(0, 8)}</p>
        <a
          href={app.url}
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-lg bg-sky-600 px-2 py-0.5 text-[10px] font-semibold text-white hover:bg-sky-700 transition"
        >
          Visit
        </a>
      </div>
    </div>
  )
}
