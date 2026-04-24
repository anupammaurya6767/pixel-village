import * as Phaser from 'phaser'

const S = 3

export interface HutConfig {
  scene: Phaser.Scene
  x: number
  y: number
  agentId: string
  name: string
  role: string
  onSelect: (agentId: string) => void
  selected?: boolean
  textureKey?: string
}

export default class Hut extends Phaser.GameObjects.Container {
  public agentId: string
  private label: Phaser.GameObjects.Text
  private roleLabel: Phaser.GameObjects.Text
  private selector: Phaser.GameObjects.Graphics
  private sprite: Phaser.GameObjects.Image
  private smoke: Phaser.GameObjects.Graphics[] = []

  constructor(cfg: HutConfig) {
    super(cfg.scene, cfg.x, cfg.y)
    this.agentId = cfg.agentId

    this.selector = cfg.scene.add.graphics()
    this.selector.fillStyle(0x34d399, 0.25)
    this.selector.fillEllipse(0, 16, 110, 36)
    this.selector.lineStyle(2, 0x6ee7b7, 0.8)
    this.selector.strokeEllipse(0, 16, 110, 36)

    const key = cfg.textureKey || 'hut-red'
    this.sprite = cfg.scene.add.image(0, 0, key).setOrigin(0.5, 1).setScale(S)

    this.label = cfg.scene.add.text(0, -120, cfg.name, {
      fontFamily: 'VT323', fontSize: '20px', color: '#fff7ed', align: 'center',
      stroke: '#1a2618', strokeThickness: 4,
      padding: { left: 5, right: 5, top: 2, bottom: 2 },
    }).setOrigin(0.5, 1)

    this.roleLabel = cfg.scene.add.text(0, -100, cfg.role, {
      fontFamily: 'Oxanium', fontSize: '10px', color: '#a3e635', align: 'center',
      stroke: '#1a2618', strokeThickness: 3,
      padding: { left: 4, right: 4, top: 1, bottom: 1 },
    }).setOrigin(0.5, 1)

    this.add([this.selector, this.sprite, this.label, this.roleLabel])
    this.selector.setVisible(Boolean(cfg.selected))

    this.addSmoke(cfg.scene)

    this.setSize(120, 150)
    this.setInteractive(new Phaser.Geom.Rectangle(-60, -150, 120, 150), Phaser.Geom.Rectangle.Contains)
    this.setDepth(cfg.y)

    cfg.scene.add.existing(this)

    this.on('pointerdown', () => cfg.onSelect(cfg.agentId))
    this.on('pointerover', () => {
      this.sprite.setTint(0xfde68a)
      cfg.scene.tweens.add({ targets: this, y: cfg.y - 4, duration: 100, yoyo: true })
    })
    this.on('pointerout', () => this.sprite.clearTint())

    this.updateData(cfg.name, cfg.role, Boolean(cfg.selected))
  }

  private addSmoke(scene: Phaser.Scene) {
    for (let i = 0; i < 3; i++) {
      const dot = scene.add.graphics()
      dot.fillStyle(0xcccccc, 0.35)
      dot.fillCircle(0, 0, 2)
      dot.setPosition(15, -90)
      this.add(dot)
      this.smoke.push(dot)

      scene.tweens.add({
        targets: dot,
        y: -120 - Math.random() * 20,
        x: 15 + (Math.random() - 0.5) * 15,
        alpha: { from: 0.35, to: 0 },
        scaleX: { from: 1, to: 1.8 },
        scaleY: { from: 1, to: 1.8 },
        duration: 2200 + Math.random() * 1200,
        delay: i * 700,
        repeat: -1,
        onRepeat: () => {
          dot.setPosition(15 + (Math.random() - 0.5) * 4, -90)
          dot.setAlpha(0.35).setScale(1)
        },
      })
    }
  }

  updateData(name: string, _role: string, selected: boolean) {
    this.label.setText(name)
    this.selector.setVisible(selected)
    this.setScale(selected ? 1.06 : 1)
  }

  playSpawnAnimation() {
    const glow = this.scene.add.image(this.x, this.y - 20, 'glow').setAlpha(0).setScale(S).setDepth(-1)
    this.scene.tweens.add({
      targets: glow,
      alpha: { from: 0.9, to: 0 },
      scaleX: { from: S, to: S * 4 },
      scaleY: { from: S, to: S * 4 },
      duration: 1200, ease: 'Quad.easeOut',
      onComplete: () => glow.destroy(),
    })

    for (let i = 0; i < 10; i++) {
      const spark = this.scene.add.graphics()
      spark.fillStyle([0x4ade80, 0x86efac, 0xfbbf24, 0xfde68a][i % 4], 0.9)
      spark.fillRect(0, 0, 3, 3)
      spark.setPosition(this.x, this.y - 40).setDepth(9999)

      const angle = (i / 10) * Math.PI * 2
      const dist = 50 + Math.random() * 30
      this.scene.tweens.add({
        targets: spark,
        x: this.x + Math.cos(angle) * dist,
        y: this.y - 40 + Math.sin(angle) * dist,
        alpha: 0, duration: 600 + Math.random() * 400, ease: 'Quad.easeOut',
        onComplete: () => spark.destroy(),
      })
    }

    this.setScale(0)
    this.scene.tweens.add({ targets: this, scaleX: 1, scaleY: 1, duration: 500, ease: 'Back.easeOut' })
  }
}
