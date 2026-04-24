import axios from 'axios'
import type { Agent, DeployedApp } from '../store/villageStore'

const api = axios.create({ baseURL: '' })

const API_HOST = 'localhost:8080'

type ApiAgent = {
  agent_id: string
  name: string
  role: string
  goal: string
  parent_id: string | null
  created_at: string
}

function toAgent(a: ApiAgent): Agent {
  return { id: a.agent_id, name: a.name, role: a.role, goal: a.goal, parent_id: a.parent_id, created_at: a.created_at }
}

export function toProxyUrl(appName: string): string {
  return `http://${API_HOST}/proxy/${appName}/`
}

export async function fetchAgents(): Promise<Agent[]> {
  const res = await api.get<ApiAgent[]>('/agents')
  return res.data.map(toAgent)
}

export async function createAgent(name: string, role: string, goal: string): Promise<Agent> {
  const res = await api.post<ApiAgent>('/agents', { name, role, goal })
  return toAgent(res.data)
}

export interface IdeaResult {
  id: string
  agent_id: string
  agent_name: string
  content: string
  tags: string[]
  type: string
  created_at: string
  similarity: number
}

export async function searchIdeas(query: string, limit = 10): Promise<IdeaResult[]> {
  const res = await api.get<{ query: string; results: IdeaResult[] }>('/ideas/search', {
    params: { q: query, limit },
  })
  return res.data.results
}

export interface HealingEvent {
  id: string
  app_name: string
  error_type: string
  error_detail: string
  status: string
  repair_attempts: number
  judge_verdict: { approved?: boolean; confidence?: number; reasoning?: string } | null
  resolved_at: string | null
  created_at: string
}

export interface HealingStatus {
  total_events: number
  resolved: number
  failed: number
  active_healings: number
  monitored_apps: number
  success_rate: number
}

export async function fetchHealingEvents(limit = 20): Promise<HealingEvent[]> {
  const res = await api.get<HealingEvent[]>('/healing/events', { params: { limit } })
  return res.data
}

export async function fetchHealingStatus(): Promise<HealingStatus> {
  const res = await api.get<HealingStatus>('/healing/status')
  return res.data
}

export async function triggerHealing(appName: string): Promise<{ healing_event_id: string }> {
  const res = await api.post<{ healing_event_id: string }>('/healing/trigger', { app_name: appName })
  return res.data
}

// ── Evolution API ───────────────────────────────────────────────────
export interface TaskOutcome {
  id: string
  agent_id: string
  agent_name: string
  task: string
  success: boolean
  duration_seconds: number | null
  tool_calls_count: number
  reflection: {
    lesson_learned?: string
    suggested_improvement?: string
    what_went_right?: string[]
    what_went_wrong?: string[]
    skill_extracted?: { name: string; description: string } | null
    confidence?: number
  } | null
  created_at: string
}

export interface EvolutionStats {
  total_task_outcomes: number
  success_count: number
  failure_count: number
  success_rate: number
  total_skills: number
  meta_agent_rewrites: number
  agents_with_reflections: number
}

export interface PromptVersionInfo {
  id: string
  version: number
  created_by: string
  change_summary: string | null
  performance_score: string | null
  created_at: string
}

export interface SkillInfo {
  id: string
  name: string
  description: string
  code_template: string
  task_type: string
  success_count: number
  similarity: number
}

export async function fetchEvolutionStats(): Promise<EvolutionStats> {
  const res = await api.get<EvolutionStats>('/evolution/stats')
  return res.data
}

export async function fetchTaskOutcomes(agentId?: string, limit = 20): Promise<TaskOutcome[]> {
  const params: Record<string, string | number> = { limit }
  if (agentId) params.agent_id = agentId
  const res = await api.get<TaskOutcome[]>('/evolution/outcomes', { params })
  return res.data
}

export async function fetchPromptHistory(agentId: string): Promise<PromptVersionInfo[]> {
  const res = await api.get<PromptVersionInfo[]>(`/evolution/prompts/${agentId}`)
  return res.data
}

export async function fetchSkills(agentId?: string): Promise<SkillInfo[]> {
  const params: Record<string, string | number> = { limit: 50 }
  if (agentId) params.agent_id = agentId
  const res = await api.get<SkillInfo[]>('/evolution/skills', { params })
  return res.data
}

export async function triggerMetaAgent(agentId: string): Promise<{ success: boolean; version: number; change_summary: string }> {
  const res = await api.post('/evolution/meta-agent/trigger', { agent_id: agentId })
  return res.data
}

// ── Self-Play API ──────────────────────────────────────────────────
export interface SelfPlayStats {
  total_rounds: number
  passed: number
  failed: number
  pass_rate: number
  avg_score: number
  avg_difficulty: number
}

export interface SelfPlayRound {
  id: string
  agent_id: string
  agent_name: string
  task: string
  difficulty: number
  passed: boolean
  score: number
  judge_reasoning: string
  improvement_hint: string
  duration_seconds: number
  created_at: string
}

export async function fetchSelfPlayStats(agentId?: string): Promise<SelfPlayStats> {
  const params: Record<string, string> = {}
  if (agentId) params.agent_id = agentId
  const res = await api.get<SelfPlayStats>('/evolution/self-play/stats', { params })
  return res.data
}

export async function fetchSelfPlayRounds(agentId?: string, limit = 10): Promise<SelfPlayRound[]> {
  const params: Record<string, string | number> = { limit }
  if (agentId) params.agent_id = agentId
  const res = await api.get<SelfPlayRound[]>('/evolution/self-play/rounds', { params })
  return res.data
}

export async function triggerSelfPlay(agentId: string): Promise<any> {
  const res = await api.post('/evolution/self-play/trigger', { agent_id: agentId })
  return res.data
}

// ── A2A API ────────────────────────────────────────────────────────
export interface AgentCard {
  name: string
  description: string
  url: string
  a2a_endpoint: string
  version: string
  skills: { id: string; name: string; description: string }[]
}

export async function fetchAgentCard(): Promise<AgentCard> {
  const res = await api.get<AgentCard>('/.well-known/agent.json')
  return res.data
}

// ── Spawn Tree API ────────────────────────────────────────────────
export interface SpawnTreeEvent {
  parent_id: string | null
  child_id: string
  child_name: string
  reason: string
  spawned_at: string
}

export async function fetchSpawnTree(): Promise<SpawnTreeEvent[]> {
  const res = await api.get<{ events: SpawnTreeEvent[] }>('/spawn-tree')
  return res.data.events
}

// ── Agent Chat API ────────────────────────────────────────────────
export interface ChatResponse {
  response: string
  tool_calls: { tool: string; args: Record<string, unknown>; result?: string }[]
  spawned_agents: { agent_id: string; name: string; role: string }[]
}

export async function chatWithAgent(agentId: string, message: string): Promise<ChatResponse> {
  const res = await api.post<ChatResponse>(`/agents/${agentId}/chat`, { message })
  return res.data
}

export interface CostEstimate {
  idle_monthly_usd: number
  per_active_hour_usd: number
  max_monthly_usd: number
  specs: string
  note: string
}

export async function fetchCostEstimate(): Promise<CostEstimate> {
  const res = await api.get<CostEstimate>('/deploy/cost-estimate')
  return res.data
}

export async function fetchDeployedApps(): Promise<DeployedApp[]> {
  const res = await api.get<DeployedApp[]>('/apps')
  return res.data.map(a => ({
    id: a.id || a.app_name,
    app_name: a.app_name,
    url: toProxyUrl(a.app_name),
    description: a.description || '',
    agent_id: a.agent_id || '',
    language: a.language || 'python',
    created_at: a.created_at || new Date().toISOString(),
  }))
}
