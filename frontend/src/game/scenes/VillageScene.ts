import * as Phaser from 'phaser'
import Hut from '../../objects/Hut'
import AgentSprite from '../../objects/AgentSprite'
import { emitter } from '../../websocket/useVillageSocket'
import { useVillageStore } from '../../store/villageStore'

const S = 3                       // pixel art scale factor
const TILE = 16 * S               // 48px per ground tile
const COLS = 40
const ROWS = 28
const WORLD_W = COLS * TILE       // 1920
const WORLD_H = ROWS * TILE       // 1344

const HUT_SPOTS = [
  { x: 6,  y: 8 },  { x: 12, y: 6 },  { x: 18, y: 8 },
  { x: 24, y: 6 },  { x: 30, y: 8 },  { x: 9,  y: 13 },
  { x: 15, y: 14 }, { x: 21, y: 13 }, { x: 27, y: 14 },
  { x: 6,  y: 19 }, { x: 12, y: 20 }, { x: 18, y: 19 },
  { x: 24, y: 20 }, { x: 30, y: 19 }, { x: 9,  y: 24 },
  { x: 15, y: 25 }, { x: 21, y: 24 }, { x: 27, y: 25 },
]

const HUT_KEYS = ['hut-red', 'hut-blue', 'hut-green', 'hut-purple', 'hut-gold']
const AGENT_KEYS = ['agent-blue', 'agent-red', 'agent-green', 'agent-purple', 'agent-orange']

function gridPos(idx: number) {
  if (idx < HUT_SPOTS.length) {
    const s = HUT_SPOTS[idx]
    return { x: s.x * TILE + TILE / 2, y: s.y * TILE + TILE / 2 }
  }
  const overflow = idx - HUT_SPOTS.length
  const col = overflow % 6
  const row = Math.floor(overflow / 6)
  return { x: (5 + col * 5) * TILE, y: (27 + row * 4) * TILE }
}

// path grid: which tiles are paths
const pathTiles = new Set<string>()
function markPath(x0: number, y0: number, x1: number, y1: number) {
  const dx = Math.sign(x1 - x0), dy = Math.sign(y1 - y0)
  let x = x0, y = y0
  while (x !== x1 || y !== y1) {
    pathTiles.add(`${x},${y}`)
    pathTiles.add(`${x + 1},${y}`)
    pathTiles.add(`${x - 1},${y}`)
    if (x !== x1) x += dx; else y += dy
  }
  pathTiles.add(`${x1},${y1}`)
  pathTiles.add(`${x1 + 1},${y1}`)
  pathTiles.add(`${x1 - 1},${y1}`)
}
// main horizontal road
for (let x = 2; x < COLS - 2; x++) { pathTiles.add(`${x},11`); pathTiles.add(`${x},12`) }
// vertical road
for (let y = 3; y < ROWS - 2; y++) { pathTiles.add(`19,${y}`); pathTiles.add(`20,${y}`) }
// side paths
markPath(9, 12, 9, 17); markPath(12, 12, 12, 17)
markPath(27, 12, 27, 17); markPath(30, 12, 30, 17)
markPath(6, 11, 6, 8); markPath(18, 11, 18, 8)
markPath(24, 11, 24, 6); markPath(30, 11, 30, 8)
markPath(6, 12, 6, 19); markPath(12, 12, 12, 20)
markPath(18, 12, 18, 19); markPath(24, 12, 24, 20)
markPath(30, 12, 30, 19)

// deploy building spots — along the right side of the vertical road
const DEPLOY_SPOTS = [
  { x: 33, y: 6 },  { x: 35, y: 9 },  { x: 33, y: 13 },
  { x: 35, y: 16 }, { x: 33, y: 19 }, { x: 35, y: 22 },
  { x: 33, y: 25 }, { x: 35, y: 25 }, { x: 7,  y: 25 },
  { x: 13, y: 25 },
]

function deployPos(idx: number) {
  if (idx < DEPLOY_SPOTS.length) {
    const s = DEPLOY_SPOTS[idx]
    return { x: s.x * TILE + TILE / 2, y: s.y * TILE + TILE / 2 }
  }
  const overflow = idx - DEPLOY_SPOTS.length
  const col = overflow % 4
  const row = Math.floor(overflow / 4)
  return { x: (33 + col * 2) * TILE, y: (26 + row * 3) * TILE }
}

export default class VillageScene extends Phaser.Scene {
  private huts = new Map<string, Hut>()
  private agentSprites = new Map<string, AgentSprite>()
  private deployBuildings = new Map<string, Phaser.GameObjects.Container>()
  private unsubscribeStore?: () => void
  private onSpawned?: (p: { agent_id: string; name: string; role: string; parent_id: string | null }) => void
  private onDeployed?: (p: { agent_id: string; app_name: string; url: string; description: string }) => void
  private onMessage?: (p: { agent_id: string; name: string; message_preview: string; response_preview: string }) => void
  private onHealing?: (p: { agent_id: string; app_name: string; error_type: string; status: string }) => void
  private onSelfPlay?: (p: { round_id: string; agent_id: string; task: string; passed: boolean; score: number }) => void
  private onEvolution?: (p: { agent_id: string; skill_name: string; agent_name: string }) => void

  constructor() { super({ key: 'VillageScene' }) }

  create() {
    this.drawTiledGround()
    this.drawWater()
    this.placeForest()
    this.placeDecor()

    this.cameras.main.setBounds(0, 0, WORLD_W, WORLD_H)
    this.cameras.main.setZoom(1.0)
    this.cameras.main.centerOn(WORLD_W / 2, WORLD_H / 2)
    this.input.mouse?.disableContextMenu()

    this.add.zone(0, 0, WORLD_W, WORLD_H).setOrigin(0).setInteractive({ useHandCursor: false }).setDepth(-200)
      .on('pointerdown', () => useVillageStore.getState().selectAgent(null))

    this.input.on('pointermove', (p: Phaser.Input.Pointer) => {
      if (p.rightButtonDown()) {
        this.cameras.main.scrollX -= p.velocity.x / (3.7 * this.cameras.main.zoom)
        this.cameras.main.scrollY -= p.velocity.y / (3.7 * this.cameras.main.zoom)
      }
    })
    this.input.on('wheel', (_p: Phaser.Input.Pointer, _g: Phaser.GameObjects.GameObject, _dx: number, dy: number) => {
      const cam = this.cameras.main
      cam.zoom = Phaser.Math.Clamp(cam.zoom - dy * 0.0012, 0.45, 2.2)
    })

    this.syncFromStore()
    this.unsubscribeStore = useVillageStore.subscribe(() => this.syncFromStore())

    this.onSpawned = ({ agent_id }) => this.huts.get(agent_id)?.playSpawnAnimation()
    emitter.on('AGENT_SPAWNED', this.onSpawned)

    this.onDeployed = ({ app_name }) => {
      const building = this.deployBuildings.get(app_name)
      if (building) this.playDeployAnimation(building)
    }
    emitter.on('BUILDING_DEPLOYED', this.onDeployed)

    this.onMessage = ({ agent_id, response_preview }) => {
      const sprite = this.agentSprites.get(agent_id)
      if (!sprite) return
      sprite.showSpeechBubble(response_preview || 'thinking...')
      const others = Array.from(this.agentSprites.entries()).filter(([id]) => id !== agent_id)
      if (others.length > 0) {
        const [, target] = others[Math.floor(Math.random() * others.length)]
        sprite.walkTo(target.x, target.y)
      }
    }
    emitter.on('AGENT_MESSAGE', this.onMessage)

    this.onHealing = ({ app_name }) => {
      const building = this.deployBuildings.get(app_name)
      if (building) this.playHealingGlow(building)
    }
    emitter.on('HEALING_DETECTED', this.onHealing)

    this.onSelfPlay = ({ agent_id, passed }) => {
      const sprite = this.agentSprites.get(agent_id)
      if (sprite) this.playResultEffect(sprite.x, sprite.y, passed)
    }
    emitter.on('SELF_PLAY_ROUND', this.onSelfPlay)

    this.onEvolution = ({ agent_id }) => {
      const sprite = this.agentSprites.get(agent_id)
      if (sprite) this.playGoldSparkle(sprite.x, sprite.y)
    }
    emitter.on('EVOLUTION_SKILL', this.onEvolution)

    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => {
      this.unsubscribeStore?.()
      if (this.onSpawned) emitter.off('AGENT_SPAWNED', this.onSpawned)
      if (this.onDeployed) emitter.off('BUILDING_DEPLOYED', this.onDeployed)
      if (this.onMessage) emitter.off('AGENT_MESSAGE', this.onMessage)
      if (this.onHealing) emitter.off('HEALING_DETECTED', this.onHealing)
      if (this.onSelfPlay) emitter.off('SELF_PLAY_ROUND', this.onSelfPlay)
      if (this.onEvolution) emitter.off('EVOLUTION_SKILL', this.onEvolution)
    })

    this.addHud()
    this.addLeafParticles()
  }

  private syncFromStore() {
    const { agents, selectedAgentId, selectAgent, deployedApps } = useVillageStore.getState()
    const valid = agents.filter(a => Boolean(a.id))
    const ids = new Set(valid.map(a => a.id))

    // sync agent huts
    this.huts.forEach((hut, id) => {
      if (!ids.has(id)) {
        hut.destroy(); this.huts.delete(id)
        const sp = this.agentSprites.get(id)
        if (sp) { sp.destroy(); this.agentSprites.delete(id) }
      }
    })

    valid.forEach((agent, i) => {
      const pos = gridPos(i)
      const hutKey = HUT_KEYS[i % HUT_KEYS.length]
      const agentKey = AGENT_KEYS[i % AGENT_KEYS.length]
      const cur = this.huts.get(agent.id)

      if (!cur) {
        const hut = new Hut({
          scene: this, x: pos.x, y: pos.y,
          agentId: agent.id, name: agent.name, role: agent.role,
          onSelect: selectAgent, selected: agent.id === selectedAgentId,
          textureKey: hutKey,
        })
        hut.setDepth(pos.y + 30)
        this.huts.set(agent.id, hut)

        const sp = new AgentSprite(this, pos.x + 10, pos.y + 30, agentKey, agent.name)
        sp.setDepth(pos.y + 50)
        this.agentSprites.set(agent.id, sp)
        return
      }
      cur.setPosition(pos.x, pos.y)
      cur.setDepth(pos.y + 30)
      cur.updateData(agent.name, agent.role, agent.id === selectedAgentId)
      const sp = this.agentSprites.get(agent.id)
      if (sp) sp.updateHome(pos.x + 10, pos.y + 30)
    })

    // sync deploy buildings
    const appNames = new Set(deployedApps.map(a => a.app_name))

    this.deployBuildings.forEach((bld, name) => {
      if (!appNames.has(name)) {
        bld.destroy()
        this.deployBuildings.delete(name)
      }
    })

    deployedApps.forEach((app, i) => {
      if (this.deployBuildings.has(app.app_name)) return

      const pos = deployPos(i)
      const container = this.add.container(pos.x, pos.y)

      const sprite = this.add.image(0, 0, 'deploy-building').setOrigin(0.5, 1).setScale(S)
      const label = this.add.text(0, -115, app.app_name, {
        fontFamily: 'VT323', fontSize: '16px', color: '#bbddff',
        stroke: '#1a2030', strokeThickness: 4,
        padding: { left: 4, right: 4, top: 2, bottom: 2 },
      }).setOrigin(0.5, 1)

      const tag = this.add.text(0, -98, 'DEPLOYED', {
        fontFamily: 'Oxanium', fontSize: '8px', color: '#4ade80',
        stroke: '#1a2618', strokeThickness: 2,
        padding: { left: 3, right: 3, top: 1, bottom: 1 },
      }).setOrigin(0.5, 1)

      container.add([sprite, label, tag])
      container.setSize(110, 130)
      container.setDepth(pos.y + 30)

      // signal light blink
      const light = this.add.graphics()
      light.fillStyle(0xffaa00, 0.8)
      light.fillCircle(0, 0, 3)
      light.setPosition(0, -105)
      container.add(light)
      this.tweens.add({
        targets: light, alpha: { from: 0.9, to: 0.2 },
        duration: 800, yoyo: true, repeat: -1,
      })

      this.deployBuildings.set(app.app_name, container)
    })
  }

  private playDeployAnimation(building: Phaser.GameObjects.Container) {
    const glow = this.add.image(building.x, building.y - 20, 'glow').setAlpha(0).setScale(S).setDepth(-1)
    this.tweens.add({
      targets: glow,
      alpha: { from: 0.9, to: 0 },
      scaleX: { from: S, to: S * 4 },
      scaleY: { from: S, to: S * 4 },
      duration: 1200, ease: 'Quad.easeOut',
      onComplete: () => glow.destroy(),
    })

    for (let i = 0; i < 14; i++) {
      const spark = this.add.graphics()
      spark.fillStyle([0x3b82f6, 0x60a5fa, 0xfbbf24, 0x4ade80][i % 4], 0.9)
      spark.fillRect(0, 0, 3, 3)
      spark.setPosition(building.x, building.y - 50).setDepth(9999)

      const angle = (i / 14) * Math.PI * 2
      const dist = 50 + Math.random() * 40
      this.tweens.add({
        targets: spark,
        x: building.x + Math.cos(angle) * dist,
        y: building.y - 50 + Math.sin(angle) * dist,
        alpha: 0, duration: 700 + Math.random() * 400, ease: 'Quad.easeOut',
        onComplete: () => spark.destroy(),
      })
    }

    building.setScale(0)
    this.tweens.add({ targets: building, scaleX: 1, scaleY: 1, duration: 600, ease: 'Back.easeOut' })
  }

  private playHealingGlow(building: Phaser.GameObjects.Container) {
    const glow = this.add.graphics().setDepth(building.depth - 1)
    glow.setPosition(building.x, building.y - 40)

    let frame = 0
    const timer = this.time.addEvent({
      delay: 80,
      repeat: 20,
      callback: () => {
        glow.clear()
        const alpha = 0.3 + Math.sin(frame * 0.5) * 0.2
        const radius = 50 + Math.sin(frame * 0.3) * 10
        glow.fillStyle(0xff3333, alpha)
        glow.fillCircle(0, 0, radius)
        glow.fillStyle(0xff6666, alpha * 0.5)
        glow.fillCircle(0, 0, radius * 1.4)
        frame++
      },
    })
    this.time.delayedCall(1800, () => {
      this.tweens.add({ targets: glow, alpha: 0, duration: 400, onComplete: () => glow.destroy() })
    })
  }

  private playGoldSparkle(x: number, y: number) {
    for (let i = 0; i < 18; i++) {
      const spark = this.add.graphics()
      spark.fillStyle([0xfbbf24, 0xfde68a, 0xf59e0b, 0xfcd34d][i % 4], 0.95)
      spark.fillRect(0, 0, 3, 3)
      spark.setPosition(x, y - 30).setDepth(9999)

      const angle = (i / 18) * Math.PI * 2
      const dist = 40 + Math.random() * 50
      this.tweens.add({
        targets: spark,
        x: x + Math.cos(angle) * dist,
        y: y - 30 + Math.sin(angle) * dist * 0.6,
        alpha: 0, duration: 800 + Math.random() * 400, ease: 'Quad.easeOut',
        onComplete: () => spark.destroy(),
      })
    }

    const star = this.add.text(x, y - 60, '★', {
      fontSize: '24px', color: '#fbbf24',
      stroke: '#92400e', strokeThickness: 3,
    }).setOrigin(0.5).setDepth(9999).setAlpha(0).setScale(0.3)

    this.tweens.add({
      targets: star,
      alpha: 1, scaleX: 1.2, scaleY: 1.2, y: y - 90,
      duration: 500, ease: 'Back.easeOut',
      onComplete: () => {
        this.tweens.add({ targets: star, alpha: 0, y: y - 110, duration: 600, onComplete: () => star.destroy() })
      },
    })
  }

  private playResultEffect(x: number, y: number, passed: boolean) {
    const color = passed ? 0x4ade80 : 0xef4444
    const label = passed ? 'PASS' : 'FAIL'

    const txt = this.add.text(x, y - 50, label, {
      fontFamily: 'VT323', fontSize: '18px', color: passed ? '#4ade80' : '#ef4444',
      stroke: '#1e293b', strokeThickness: 3,
    }).setOrigin(0.5).setDepth(9999).setAlpha(0)

    this.tweens.add({
      targets: txt,
      alpha: 1, y: y - 80, duration: 400, ease: 'Back.easeOut',
      onComplete: () => {
        this.tweens.add({ targets: txt, alpha: 0, y: y - 100, duration: 600, delay: 800, onComplete: () => txt.destroy() })
      },
    })

    for (let i = 0; i < 8; i++) {
      const dot = this.add.graphics()
      dot.fillStyle(color, 0.8)
      dot.fillCircle(0, 0, 2)
      dot.setPosition(x, y - 40).setDepth(9999)
      const a = (i / 8) * Math.PI * 2
      this.tweens.add({
        targets: dot,
        x: x + Math.cos(a) * 30, y: y - 40 + Math.sin(a) * 20,
        alpha: 0, duration: 500, ease: 'Quad.easeOut',
        onComplete: () => dot.destroy(),
      })
    }
  }

  private drawTiledGround() {
    for (let row = 0; row < ROWS; row++) {
      for (let col = 0; col < COLS; col++) {
        const key = pathTiles.has(`${col},${row}`)
          ? 'path'
          : `grass-${(col * 3 + row * 7) % 4}`
        this.add.image(col * TILE, row * TILE, key).setOrigin(0).setScale(S).setDepth(-100)
      }
    }

    // path border transitions — place dense grass at edges of paths
    for (let row = 0; row < ROWS; row++) {
      for (let col = 0; col < COLS; col++) {
        if (pathTiles.has(`${col},${row}`)) {
          // check adjacent non-path tiles
          for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
            const nx = col + dx, ny = row + dy
            if (!pathTiles.has(`${nx},${ny}`) && nx >= 0 && ny >= 0 && nx < COLS && ny < ROWS) {
              this.add.image(nx * TILE, ny * TILE, 'grass-dense').setOrigin(0).setScale(S).setDepth(-99)
            }
          }
        }
      }
    }
  }

  private drawWater() {
    // lake in upper right
    const g = this.add.graphics().setDepth(-90)
    const cx = 34 * TILE, cy = 4 * TILE
    const rx = 4 * TILE, ry = 2.5 * TILE

    // outer darker ring
    g.fillStyle(0x3a7799, 0.6)
    g.fillEllipse(cx, cy, rx * 2 + 12, ry * 2 + 10)
    // sandy border
    g.fillStyle(0xc49456, 0.5)
    g.fillEllipse(cx, cy, rx * 2 + 6, ry * 2 + 6)
    // water body
    g.fillStyle(0x4499bb, 0.85)
    g.fillEllipse(cx, cy, rx * 2, ry * 2)
    // lighter center
    g.fillStyle(0x66bbdd, 0.7)
    g.fillEllipse(cx - 20, cy - 10, rx, ry * 0.8)
    // highlight ripple
    g.fillStyle(0x88ddee, 0.4)
    g.fillEllipse(cx - 30, cy - 15, 40, 12)

    // small pond lower left
    const px = 5 * TILE, py = 24 * TILE
    g.fillStyle(0x3a7799, 0.5)
    g.fillEllipse(px, py, 120, 72)
    g.fillStyle(0x4499bb, 0.8)
    g.fillEllipse(px, py, 100, 56)
    g.fillStyle(0x66bbdd, 0.5)
    g.fillEllipse(px - 10, py - 6, 40, 20)
  }

  private placeForest() {
    // dense pine borders (left, right, top, bottom)
    const pines: [number, number][] = []

    // left border - dense
    for (let y = 1; y < ROWS - 1; y += 1) {
      pines.push([0.5 + Math.random() * 1.5, y + Math.random() * 0.6])
      if (y % 2 === 0) pines.push([2 + Math.random(), y + 0.3])
    }
    // right border
    for (let y = 1; y < ROWS - 1; y += 1) {
      pines.push([COLS - 1.5 + Math.random() * 0.8, y + Math.random() * 0.6])
      if (y % 2 === 0) pines.push([COLS - 3 + Math.random(), y + 0.3])
    }
    // top border
    for (let x = 3; x < COLS - 3; x += 1.5) {
      if (x > 30 && x < 38 && true) continue // gap for lake
      pines.push([x + Math.random() * 0.5, 0.5 + Math.random() * 1.5])
      if ((x | 0) % 3 === 0) pines.push([x + 0.3, 2.5 + Math.random()])
    }
    // bottom border
    for (let x = 3; x < COLS - 3; x += 1.5) {
      pines.push([x + Math.random() * 0.5, ROWS - 1.5 + Math.random() * 0.8])
      if ((x | 0) % 3 === 0) pines.push([x + 0.3, ROWS - 3 + Math.random()])
    }

    for (const [tx, ty] of pines) {
      const px = tx * TILE, py = ty * TILE
      const scale = S * (0.9 + Math.random() * 0.4)
      this.add.image(px, py, 'pine').setOrigin(0.5, 0.9).setScale(scale).setDepth(py + 10)
    }

    // scattered oaks in mid areas
    const oaks: [number, number][] = [
      [4, 5], [4, 16], [15, 4], [25, 4], [35, 16], [35, 22],
      [8, 22], [14, 22], [26, 22], [32, 22], [10, 4], [22, 4],
    ]
    for (const [tx, ty] of oaks) {
      const px = tx * TILE, py = ty * TILE
      this.add.image(px, py, 'oak').setOrigin(0.5, 0.9).setScale(S * 1.1).setDepth(py + 10)
    }
  }

  private placeDecor() {
    // town hall at center top
    this.add.image(20 * TILE, 4.5 * TILE, 'hut-large').setOrigin(0.5, 0.9).setScale(S * 1.3).setDepth(5 * TILE)

    this.add.text(20 * TILE, 2.2 * TILE, 'PIXEL VILLAGE', {
      fontFamily: 'VT323', fontSize: '32px', color: '#fff7ed',
      stroke: '#2f3520', strokeThickness: 5,
    }).setOrigin(0.5).setDepth(9999).setAlpha(0.95)

    // well at crossroads
    this.add.image(20 * TILE, 11.5 * TILE, 'well').setScale(S * 1.2).setDepth(11.5 * TILE)

    // signs
    this.add.image(16 * TILE, 11 * TILE, 'sign').setScale(S).setDepth(11 * TILE)
    this.add.image(24 * TILE, 11 * TILE, 'sign').setScale(S).setDepth(11 * TILE)

    // hay bales clusters
    const hays: [number, number][] = [[7, 10], [7.4, 10.3], [33, 10], [33.4, 10.2], [15, 17], [28, 17]]
    for (const [tx, ty] of hays) {
      this.add.image(tx * TILE, ty * TILE, 'hay').setScale(S).setDepth(ty * TILE)
    }

    // crates
    const crates: [number, number][] = [[8, 7], [8.3, 7.4], [8, 7.6], [31, 7], [31.3, 7.3]]
    for (const [tx, ty] of crates) {
      this.add.image(tx * TILE, ty * TILE, 'crate').setScale(S).setDepth(ty * TILE)
    }

    // fences
    for (let i = 0; i < 6; i++) {
      this.add.image((5 + i * 0.8) * TILE, 7 * TILE, 'fence').setScale(S).setDepth(7 * TILE)
      this.add.image((5 + i * 0.8) * TILE, 16 * TILE, 'fence').setScale(S).setDepth(16 * TILE)
      this.add.image((29 + i * 0.8) * TILE, 7 * TILE, 'fence').setScale(S).setDepth(7 * TILE)
      this.add.image((29 + i * 0.8) * TILE, 16 * TILE, 'fence').setScale(S).setDepth(16 * TILE)
    }

    // lamps along main road
    for (let x = 5; x < COLS - 4; x += 5) {
      this.add.image(x * TILE, 10.2 * TILE, 'lamp').setScale(S).setDepth(10.2 * TILE)
    }

    // gardens
    const gardens: [number, number][] = [[10, 9], [11, 9], [28, 9], [29, 9], [10, 16], [11, 16]]
    for (const [tx, ty] of gardens) {
      this.add.image(tx * TILE, ty * TILE, 'garden').setOrigin(0).setScale(S).setDepth(-50)
    }

    // bushes
    const bushes: [number, number][] = [[14, 10], [26, 10], [14, 16], [26, 16], [8, 13], [32, 13]]
    for (const [tx, ty] of bushes) {
      this.add.image(tx * TILE, ty * TILE, 'bush').setScale(S).setDepth(ty * TILE)
    }

    // rocks
    const rocks: [number, number][] = [[16, 18], [24, 18], [4, 14], [36, 14]]
    for (const [tx, ty] of rocks) {
      this.add.image(tx * TILE, ty * TILE, 'rock').setScale(S).setDepth(ty * TILE)
    }

    // flowers scattered in grassy areas
    const flowerKeys = ['flower-red', 'flower-yellow', 'flower-purple', 'flower-white', 'flower-pink']
    for (let i = 0; i < 80; i++) {
      const fx = 3 + (i * 131) % (COLS - 6)
      const fy = 3 + (i * 97) % (ROWS - 6)
      if (pathTiles.has(`${fx},${fy}`)) continue
      const key = flowerKeys[i % flowerKeys.length]
      const px = fx * TILE + (i * 17) % TILE
      const py = fy * TILE + (i * 23) % TILE
      this.add.image(px, py, key).setScale(S * 0.8).setDepth(py).setAlpha(0.85)
    }
  }

  private addHud() {
    this.add.text(8, 8, 'Right-drag to pan  |  Scroll to zoom  |  Click homes to inspect', {
      fontFamily: 'Oxanium', fontSize: '12px', color: '#fefce8',
      stroke: '#2f5130', strokeThickness: 3,
    }).setAlpha(0.7).setDepth(10000).setScrollFactor(0)
  }

  private addLeafParticles() {
    for (let i = 0; i < 5; i++) {
      const leaf = this.add.graphics()
      leaf.fillStyle([0x5aaa4a, 0x72c264, 0x44aa44][i % 3], 0.6)
      leaf.fillRect(0, 0, 2, 2)
      leaf.setPosition(Math.random() * WORLD_W, Math.random() * WORLD_H * 0.3)
      leaf.setDepth(9999)

      this.tweens.add({
        targets: leaf,
        x: leaf.x + 300 + Math.random() * 400,
        y: leaf.y + 100 + Math.random() * 200,
        alpha: { from: 0.6, to: 0 },
        duration: 5000 + Math.random() * 3000,
        delay: i * 2000,
        repeat: -1,
        onRepeat: () => {
          leaf.setPosition(Math.random() * WORLD_W, Math.random() * WORLD_H * 0.3)
          leaf.setAlpha(0.6)
        },
      })
    }
  }
}
