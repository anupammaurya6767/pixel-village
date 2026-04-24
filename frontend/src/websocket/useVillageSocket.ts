import { useEffect, useRef } from 'react'
import { useVillageStore } from '../store/villageStore'
import { toProxyUrl } from '../api/villageApi'
import mitt from 'mitt'

export const emitter = mitt<{
  AGENT_SPAWNED: { agent_id: string; name: string; role: string; parent_id: string | null }
  BUILDING_DEPLOYED: { agent_id: string; app_name: string; url: string; description: string }
  AGENT_MESSAGE: { agent_id: string; name: string; message_preview: string; response_preview: string }
  HEALING_DETECTED: { agent_id: string; app_name: string; error_type: string; status: string }
  SELF_PLAY_ROUND: { round_id: string; agent_id: string; task: string; passed: boolean; score: number }
  EVOLUTION_SKILL: { agent_id: string; skill_name: string; agent_name: string }
}>()

export function useVillageSocket(url: string) {
  const addAgent = useVillageStore(s => s.addAgent)
  const addDeployedApp = useVillageStore(s => s.addDeployedApp)
  const setConnected = useVillageStore(s => s.setWsConnected)
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    let retryTimeout: ReturnType<typeof setTimeout>

    function connect() {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => { setConnected(true); console.log('[WS] connected') }
      ws.onclose = () => {
        setConnected(false)
        retryTimeout = setTimeout(connect, 3000)
      }
      ws.onerror = () => ws.close()

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)

          if (msg.type === 'AGENT_SPAWNED') {
            addAgent({
              id: msg.agent_id,
              name: msg.name,
              role: msg.role,
              goal: msg.goal ?? '',
              parent_id: msg.parent_id ?? null,
              created_at: new Date().toISOString(),
            })
            emitter.emit('AGENT_SPAWNED', {
              agent_id: msg.agent_id,
              name: msg.name,
              role: msg.role,
              parent_id: msg.parent_id ?? null,
            })
          }

          if (msg.type === 'BUILDING_DEPLOYED') {
            const proxyUrl = toProxyUrl(msg.app_name)
            addDeployedApp({
              id: msg.app_name,
              app_name: msg.app_name,
              url: proxyUrl,
              description: msg.description || '',
              agent_id: msg.agent_id,
              language: msg.language || 'python',
              created_at: new Date().toISOString(),
            })
            emitter.emit('BUILDING_DEPLOYED', {
              agent_id: msg.agent_id,
              app_name: msg.app_name,
              url: proxyUrl,
              description: msg.description || '',
            })
          }

          if (msg.type === 'AGENT_MESSAGE') {
            emitter.emit('AGENT_MESSAGE', {
              agent_id: msg.agent_id,
              name: msg.name,
              message_preview: msg.message_preview || '',
              response_preview: msg.response_preview || '',
            })
          }

          if (msg.type === 'HEALING_DETECTED') {
            emitter.emit('HEALING_DETECTED', {
              agent_id: msg.agent_id || '',
              app_name: msg.app_name,
              error_type: msg.error_type || '',
              status: msg.status || 'detected',
            })
          }

          if (msg.type === 'SELF_PLAY_ROUND') {
            emitter.emit('SELF_PLAY_ROUND', {
              round_id: msg.round_id,
              agent_id: msg.agent_id,
              task: msg.task || '',
              passed: msg.passed ?? false,
              score: msg.score ?? 0,
            })
          }

          if (msg.type === 'EVOLUTION_SKILL') {
            emitter.emit('EVOLUTION_SKILL', {
              agent_id: msg.agent_id,
              skill_name: msg.skill_name || '',
              agent_name: msg.agent_name || '',
            })
          }
        } catch (e) { console.warn('[WS] parse error', e) }
      }
    }

    connect()
    return () => { clearTimeout(retryTimeout); wsRef.current?.close() }
  }, [url])
}
