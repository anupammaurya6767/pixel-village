import * as Phaser from 'phaser'

const S = 3

export default class AgentSprite extends Phaser.GameObjects.Container {
  private bodySprite: Phaser.GameObjects.Image
  private homeX: number
  private homeY: number
  private walkTween?: Phaser.Tweens.Tween
  private idleTimer?: Phaser.Time.TimerEvent
  private speechBubble?: Phaser.GameObjects.Container
  private isWalking = false

  constructor(scene: Phaser.Scene, x: number, y: number, textureKey: string, _name: string) {
    super(scene, x, y)
    this.homeX = x
    this.homeY = y

    const shadow = scene.add.graphics()
    shadow.fillStyle(0x000000, 0.15)
    shadow.fillEllipse(0, 6, 16, 6)
    this.add(shadow)

    this.bodySprite = scene.add.image(0, 0, textureKey).setOrigin(0.5, 1).setScale(S)
    this.add(this.bodySprite)

    scene.add.existing(this)
    this.startIdleLoop()
  }

  updateHome(x: number, y: number) {
    this.homeX = x
    this.homeY = y
  }

  private startIdleLoop() {
    this.idleTimer = this.scene.time.addEvent({
      delay: 3000 + Math.random() * 4000,
      callback: () => Math.random() > 0.4 ? this.wander() : this.idle(),
      loop: true,
    })
  }

  private wander() {
    const ox = this.homeX + (Math.random() - 0.5) * 70
    const oy = this.homeY + (Math.random() - 0.5) * 30
    this.bodySprite.setFlipX(ox - this.x < 0)

    this.walkTween = this.scene.tweens.add({
      targets: this, x: ox, y: oy,
      duration: 1000 + Math.random() * 800, ease: 'Sine.easeInOut',
      onUpdate: () => this.setDepth(this.y + 50),
    })

    this.scene.tweens.add({
      targets: this.bodySprite,
      y: { from: 0, to: -2 }, duration: 180, yoyo: true, repeat: 4,
    })
  }

  private idle() {
    this.scene.tweens.add({
      targets: this.bodySprite,
      y: { from: 0, to: -1 }, duration: 400, yoyo: true,
    })
  }

  walkTo(targetX: number, targetY: number, onComplete?: () => void) {
    if (this.isWalking) return
    this.isWalking = true
    this.idleTimer?.destroy()

    const dist = Phaser.Math.Distance.Between(this.x, this.y, targetX, targetY)
    const duration = Math.max(800, dist * 3)
    this.bodySprite.setFlipX(targetX - this.x < 0)

    this.walkTween = this.scene.tweens.add({
      targets: this, x: targetX, y: targetY,
      duration, ease: 'Sine.easeInOut',
      onUpdate: () => this.setDepth(this.y + 50),
      onComplete: () => {
        this.isWalking = false
        onComplete?.()
        this.scene.time.delayedCall(2000, () => this.walkHome())
      },
    })

    const steps = Math.floor(duration / 180)
    this.scene.tweens.add({
      targets: this.bodySprite,
      y: { from: 0, to: -2 }, duration: 180, yoyo: true, repeat: steps,
    })
  }

  walkHome() {
    if (this.isWalking) return
    this.isWalking = true
    this.bodySprite.setFlipX(this.homeX - this.x < 0)
    const dist = Phaser.Math.Distance.Between(this.x, this.y, this.homeX, this.homeY)
    const duration = Math.max(600, dist * 3)

    this.walkTween = this.scene.tweens.add({
      targets: this, x: this.homeX, y: this.homeY,
      duration, ease: 'Sine.easeInOut',
      onUpdate: () => this.setDepth(this.y + 50),
      onComplete: () => {
        this.isWalking = false
        this.startIdleLoop()
      },
    })

    const steps = Math.floor(duration / 180)
    this.scene.tweens.add({
      targets: this.bodySprite,
      y: { from: 0, to: -2 }, duration: 180, yoyo: true, repeat: steps,
    })
  }

  showSpeechBubble(text: string, duration = 3000) {
    this.speechBubble?.destroy()

    const bubble = this.scene.add.container(0, -45)

    const bg = this.scene.add.graphics()
    const maxW = 120
    const truncated = text.length > 40 ? text.slice(0, 37) + '...' : text
    const label = this.scene.add.text(0, 0, truncated, {
      fontFamily: 'Oxanium', fontSize: '9px', color: '#1e293b',
      wordWrap: { width: maxW - 12 },
      padding: { left: 4, right: 4, top: 3, bottom: 3 },
    }).setOrigin(0.5)

    const w = Math.min(maxW, label.width + 16)
    const h = label.height + 8
    bg.fillStyle(0xffffff, 0.92)
    bg.fillRoundedRect(-w / 2, -h / 2, w, h, 6)
    bg.lineStyle(1, 0x94a3b8, 0.6)
    bg.strokeRoundedRect(-w / 2, -h / 2, w, h, 6)

    const tail = this.scene.add.graphics()
    tail.fillStyle(0xffffff, 0.92)
    tail.fillTriangle(-4, h / 2, 4, h / 2, 0, h / 2 + 6)

    bubble.add([bg, tail, label])
    this.add(bubble)
    this.speechBubble = bubble

    bubble.setAlpha(0).setScale(0.5)
    this.scene.tweens.add({ targets: bubble, alpha: 1, scaleX: 1, scaleY: 1, duration: 200, ease: 'Back.easeOut' })
    this.scene.time.delayedCall(duration, () => {
      if (!bubble.scene) return
      this.scene.tweens.add({
        targets: bubble, alpha: 0, scaleY: 0, duration: 200,
        onComplete: () => { bubble.destroy(); if (this.speechBubble === bubble) this.speechBubble = undefined },
      })
    })
  }

  destroy() {
    this.walkTween?.destroy()
    this.idleTimer?.destroy()
    this.speechBubble?.destroy()
    super.destroy()
  }
}
