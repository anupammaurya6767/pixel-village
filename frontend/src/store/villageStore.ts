import { create } from 'zustand'

export interface Agent {
  id: string
  name: string
  role: string
  goal: string
  parent_id: string | null
  created_at: string
}

export interface DeployedApp {
  id: string
  app_name: string
  url: string
  description: string
  agent_id: string
  language: string
  created_at: string
}

interface VillageState {
  agents: Agent[]
  deployedApps: DeployedApp[]
  selectedAgentId: string | null
  wsConnected: boolean
  setAgents: (agents: Agent[]) => void
  addAgent: (agent: Agent) => void
  selectAgent: (id: string | null) => void
  setWsConnected: (v: boolean) => void
  setDeployedApps: (apps: DeployedApp[]) => void
  addDeployedApp: (app: DeployedApp) => void
}

const demoAgents: Agent[] = [
  { id: 'demo-adam', name: 'Adam', role: 'Founder', goal: 'Build Pixel Village.', parent_id: null, created_at: new Date().toISOString() },
  { id: 'demo-eve', name: 'Eve', role: 'Builder', goal: 'Construct community spaces.', parent_id: null, created_at: new Date().toISOString() },
  { id: 'demo-kai', name: 'Kai', role: 'Researcher', goal: 'Study the environment.', parent_id: null, created_at: new Date().toISOString() },
]

export const useVillageStore = create<VillageState>((set) => ({
  agents: demoAgents,
  deployedApps: [],
  selectedAgentId: demoAgents[0]?.id ?? null,
  wsConnected: false,
  setAgents: (agents) =>
    set((state) => {
      if (agents.length === 0) {
        return { agents: state.agents, selectedAgentId: state.selectedAgentId ?? state.agents[0]?.id ?? null }
      }
      const selectedExists = state.selectedAgentId ? agents.some(a => a.id === state.selectedAgentId) : false
      return { agents, selectedAgentId: selectedExists ? state.selectedAgentId : agents[0]?.id ?? null }
    }),
  addAgent: (agent) =>
    set((state) => {
      if (state.agents.some(a => a.id === agent.id)) return { agents: state.agents }
      return { agents: [...state.agents, agent] }
    }),
  selectAgent: (id) => set({ selectedAgentId: id }),
  setWsConnected: (wsConnected) => set({ wsConnected }),
  setDeployedApps: (deployedApps) => set({ deployedApps }),
  addDeployedApp: (app) =>
    set((state) => {
      if (state.deployedApps.some(a => a.app_name === app.app_name)) return { deployedApps: state.deployedApps }
      return { deployedApps: [...state.deployedApps, app] }
    }),
}))
