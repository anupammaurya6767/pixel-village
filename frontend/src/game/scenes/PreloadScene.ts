import * as Phaser from 'phaser'

export default class PreloadScene extends Phaser.Scene {
  constructor() { super({ key: 'PreloadScene' }) }

  preload() {
    const bar = this.add.graphics()
    this.load.on('progress', (v: number) => {
      bar.clear().fillStyle(0x4a90e2).fillRect(this.scale.width / 2 - 160, this.scale.height / 2 - 10, 320 * v, 20)
    })
  }

  create() {
    this.genGrassTiles()
    this.genPathTiles()
    this.genPineTree()
    this.genOakTree()
    this.genHuts()
    this.genLargeHut()
    this.genDeployBuilding()
    this.genAgents()
    this.genDecor()
    this.genGlow()
    this.scene.start('VillageScene')
  }

  private p(g: Phaser.GameObjects.Graphics, x: number, y: number, c: number, a = 1) {
    g.fillStyle(c, a); g.fillRect(x, y, 1, 1)
  }

  private genGrassTiles() {
    for (let v = 0; v < 4; v++) {
      const g = this.make.graphics()
      for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
        const h = (x * 7 + y * 13 + v * 37) % 100
        let c = 0x5dac4e
        if (h < 15) c = 0x6abb5a
        else if (h < 30) c = 0x52a045
        else if (h < 50) c = 0x5aaa4c
        else if (h > 90) c = 0x4e9e40
        this.p(g, x, y, c)
      }
      // grass tufts
      const seed = v * 11
      for (let i = 0; i < 3; i++) {
        const gx = (seed + i * 5) % 14 + 1
        const gy = (seed + i * 7) % 14 + 1
        this.p(g, gx, gy, 0x72c462)
        this.p(g, gx, gy - 1, 0x72c462)
      }
      // dark accent dots
      this.p(g, (seed + 3) % 15, (seed + 9) % 15, 0x498f3c)
      g.generateTexture(`grass-${v}`, 16, 16); g.destroy()
    }

    // dense grass patch
    const gd = this.make.graphics()
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) this.p(gd, x, y, 0x5aaa4c)
    for (let i = 0; i < 12; i++) {
      const gx = (i * 5 + 3) % 15
      const gy = (i * 7 + 1) % 15
      this.p(gd, gx, gy, 0x78cc66)
      this.p(gd, gx, gy - 1, 0x7dd46c)
      this.p(gd, gx + 1, gy, 0x6ec05a)
    }
    gd.generateTexture('grass-dense', 16, 16); gd.destroy()
  }

  private genPathTiles() {
    // main path tile
    const g = this.make.graphics()
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
      const h = (x * 11 + y * 17) % 100
      let c = 0xd4a868
      if (h < 20) c = 0xdeb878
      else if (h < 40) c = 0xc89c5c
      else if (h > 85) c = 0xe8c888
      this.p(g, x, y, c)
    }
    // speckle
    for (let i = 0; i < 6; i++) {
      this.p(g, (i * 7 + 2) % 15, (i * 11 + 5) % 15, 0xccaa66, 0.5)
    }
    g.generateTexture('path', 16, 16); g.destroy()

    // path border tile (grass-to-path transition)
    const gb = this.make.graphics()
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
      if (y < 3) {
        this.p(gb, x, y, (x + y) % 3 === 0 ? 0x5dac4e : 0x5aaa4c)
      } else if (y < 6) {
        this.p(gb, x, y, x % 2 === 0 ? 0xc49456 : 0x6abb5a)
      } else {
        const h = (x * 11 + y * 17) % 100
        this.p(gb, x, y, h < 40 ? 0xd4a868 : 0xdeb878)
      }
    }
    gb.generateTexture('path-edge-top', 16, 16); gb.destroy()
  }

  private genPineTree() {
    const g = this.make.graphics()
    const w = 18, h = 28

    // shadow
    for (let x = 3; x < 15; x++) this.p(g, x, 26, 0x2d5a27, 0.3)
    for (let x = 5; x < 13; x++) this.p(g, x, 27, 0x2d5a27, 0.2)

    // trunk
    for (let y = 20; y < 26; y++) { this.p(g, 8, y, 0x5c3a1e); this.p(g, 9, y, 0x6a4724) }

    // layer 1 (bottom, widest)
    for (let row = 0; row < 8; row++) {
      const left = 9 - Math.floor(row * 1.1) - 4
      const right = 9 + Math.floor(row * 1.1) + 4
      for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
        const c = x < 9 ? 0x1a6633 : 0x228844
        this.p(g, x, 12 + row, c)
      }
    }

    // layer 2 (middle)
    for (let row = 0; row < 7; row++) {
      const left = 9 - Math.floor(row * 1.0) - 3
      const right = 9 + Math.floor(row * 1.0) + 3
      for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
        this.p(g, x, 7 + row, x < 9 ? 0x1f7a3a : 0x2a9950)
      }
    }

    // layer 3 (top, smallest)
    for (let row = 0; row < 5; row++) {
      const left = 9 - Math.floor(row * 0.8) - 2
      const right = 9 + Math.floor(row * 0.8) + 2
      for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
        this.p(g, x, 3 + row, x <= 9 ? 0x2aaa55 : 0x33bb66)
      }
    }

    // snow/highlight on tips
    this.p(g, 9, 3, 0x44cc77)
    this.p(g, 8, 7, 0x33bb66)
    this.p(g, 7, 12, 0x2aaa55)

    g.generateTexture('pine', w, h); g.destroy()
  }

  private genOakTree() {
    const g = this.make.graphics()
    const w = 20, h = 24

    // shadow
    for (let x = 3; x < 17; x++) this.p(g, x, 22, 0x2d5a27, 0.3)
    for (let x = 5; x < 15; x++) this.p(g, x, 23, 0x2d5a27, 0.2)

    // trunk
    for (let y = 16; y < 22; y++) {
      this.p(g, 9, y, 0x6a4724); this.p(g, 10, y, 0x5c3a1e)
    }
    // root bumps
    this.p(g, 8, 21, 0x6a4724); this.p(g, 11, 21, 0x5c3a1e)

    // canopy - circle built from pixels
    const cx = 10, cy = 10, r = 7
    for (let y = cy - r; y <= cy + r; y++) {
      for (let x = cx - r; x <= cx + r; x++) {
        const dx = x - cx, dy = y - cy
        if (dx * dx + dy * dy <= r * r) {
          const dist = Math.sqrt(dx * dx + dy * dy)
          let c = 0x2f8f42
          if (dist < 3) c = 0x44bb55
          else if (dist < 5) c = 0x3aad4e
          else if (dx < 0 && dy < 0) c = 0x3aad4e
          if (x >= 0 && x < w && y >= 0 && y < h) this.p(g, x, y, c)
        }
      }
    }

    // leaf highlight clusters
    this.p(g, 7, 6, 0x55cc66); this.p(g, 8, 5, 0x55cc66)
    this.p(g, 12, 7, 0x44bb55); this.p(g, 13, 8, 0x44bb55)
    // dark accent
    this.p(g, 6, 12, 0x228833); this.p(g, 14, 11, 0x228833)

    g.generateTexture('oak', w, h); g.destroy()
  }

  private genHuts() {
    const configs = [
      { key: 'hut-red', roof: 0xc44722, roofH: 0xd45d30, wall: 0xf0e4d0 },
      { key: 'hut-blue', roof: 0x3366aa, roofH: 0x4488cc, wall: 0xe4ecf0 },
      { key: 'hut-green', roof: 0x2a7a3a, roofH: 0x44aa55, wall: 0xe4f0e8 },
      { key: 'hut-purple', roof: 0x6644aa, roofH: 0x8866cc, wall: 0xece4f0 },
      { key: 'hut-gold', roof: 0xb8860b, roofH: 0xdaa520, wall: 0xf0ece4 },
    ]

    for (const cfg of configs) {
      const g = this.make.graphics()
      const w = 32, h = 36

      // shadow
      for (let x = 4; x < 28; x++) { this.p(g, x, 34, 0x2d4f3c, 0.3); this.p(g, x, 35, 0x2d4f3c, 0.15) }

      // walls
      for (let y = 16; y < 33; y++) for (let x = 6; x < 26; x++) {
        const c = (x + y) % 4 === 0 ? Phaser.Display.Color.IntegerToColor(cfg.wall).darken(4).color : cfg.wall
        this.p(g, x, y, c)
      }

      // wall outline
      for (let y = 16; y < 33; y++) { this.p(g, 5, y, 0x8b7355); this.p(g, 26, y, 0x8b7355) }
      for (let x = 5; x <= 26; x++) this.p(g, x, 33, 0x8b7355)

      // stone foundation
      for (let x = 5; x <= 26; x++) {
        this.p(g, x, 31, 0x999999)
        this.p(g, x, 32, 0x888888)
      }

      // door
      for (let y = 24; y < 33; y++) for (let x = 13; x < 19; x++) {
        this.p(g, x, y, x < 16 ? 0xa07830 : 0x8b6914)
      }
      this.p(g, 14, 28, 0xd4a04a) // knob
      for (let x = 13; x < 19; x++) this.p(g, x, 24, 0x6a4724)

      // windows
      for (let y = 19; y < 24; y++) for (let x = 7; x < 12; x++) this.p(g, x, y, 0x88bbdd)
      for (let y = 19; y < 24; y++) for (let x = 20; x < 25; x++) this.p(g, x, y, 0x88bbdd)
      // window frames
      for (let x = 7; x < 12; x++) { this.p(g, x, 19, 0x6a4724); this.p(g, x, 23, 0x6a4724) }
      for (let y = 19; y < 24; y++) { this.p(g, 7, y, 0x6a4724); this.p(g, 11, y, 0x6a4724); this.p(g, 9, y, 0x6a4724) }
      for (let x = 20; x < 25; x++) { this.p(g, x, 19, 0x6a4724); this.p(g, x, 23, 0x6a4724) }
      for (let y = 19; y < 24; y++) { this.p(g, 20, y, 0x6a4724); this.p(g, 24, y, 0x6a4724); this.p(g, 22, y, 0x6a4724) }
      // window shine
      this.p(g, 8, 20, 0xaaddee); this.p(g, 21, 20, 0xaaddee)

      // roof (triangular)
      for (let row = 0; row < 14; row++) {
        const left = 16 - row - 1
        const right = 16 + row + 1
        for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
          const c = row % 3 === 0 ? cfg.roofH : cfg.roof
          this.p(g, x, 2 + row, c)
        }
      }
      // roof outline
      for (let row = 0; row < 14; row++) {
        const left = 16 - row - 1
        const right = 16 + row + 1
        if (left >= 0) this.p(g, left, 2 + row, Phaser.Display.Color.IntegerToColor(cfg.roof).darken(20).color)
        if (right < w) this.p(g, right, 2 + row, Phaser.Display.Color.IntegerToColor(cfg.roof).darken(20).color)
      }
      // ridge line
      for (let y = 2; y < 16; y++) this.p(g, 16, y, cfg.roofH)

      // chimney
      for (let y = 0; y < 8; y++) { this.p(g, 22, y, 0x777777); this.p(g, 23, y, 0x888888); this.p(g, 24, y, 0x777777) }
      this.p(g, 21, 0, 0x666666); this.p(g, 25, 0, 0x666666)
      for (let x = 21; x <= 25; x++) this.p(g, x, 0, 0x666666)

      g.generateTexture(cfg.key, w, h); g.destroy()
    }
  }

  private genLargeHut() {
    const g = this.make.graphics()
    const w = 44, h = 44

    // shadow
    for (let x = 4; x < 40; x++) { this.p(g, x, 42, 0x2d4f3c, 0.3); this.p(g, x, 43, 0x2d4f3c, 0.15) }

    // walls
    for (let y = 20; y < 42; y++) for (let x = 6; x < 38; x++) {
      const stone = ((x + y) % 5 === 0 || (x * 3 + y * 7) % 11 === 0) ? 0xc8b898 : 0xd4c8a8
      this.p(g, x, y, stone)
    }
    // outlines
    for (let y = 20; y < 42; y++) { this.p(g, 5, y, 0x8b7355); this.p(g, 38, y, 0x8b7355) }
    for (let x = 5; x <= 38; x++) this.p(g, x, 41, 0x8b7355)

    // big door
    for (let y = 30; y < 41; y++) for (let x = 18; x < 26; x++) {
      this.p(g, x, y, x < 22 ? 0xa07830 : 0x8b6914)
    }
    for (let x = 18; x < 26; x++) this.p(g, x, 30, 0x5c3a1e)
    // arch top
    for (let x = 19; x < 25; x++) this.p(g, x, 29, 0x5c3a1e)
    for (let x = 20; x < 24; x++) this.p(g, x, 28, 0x5c3a1e)

    // windows (3)
    for (let i = 0; i < 3; i++) {
      const wx = 8 + i * 12
      for (let y = 24; y < 29; y++) for (let x = wx; x < wx + 5; x++) this.p(g, x, y, 0x88bbdd)
      for (let x = wx; x < wx + 5; x++) { this.p(g, x, 24, 0x6a4724); this.p(g, x, 28, 0x6a4724) }
      for (let y = 24; y <= 28; y++) { this.p(g, wx, y, 0x6a4724); this.p(g, wx + 4, y, 0x6a4724); this.p(g, wx + 2, y, 0x6a4724) }
      this.p(g, wx + 1, 25, 0xaaddee)
    }

    // golden roof
    for (let row = 0; row < 16; row++) {
      const left = 22 - row - 2
      const right = 22 + row + 2
      for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
        this.p(g, x, 4 + row, row % 3 === 0 ? 0xddbb44 : 0xcc9c22)
      }
    }
    // ridge
    for (let y = 4; y < 20; y++) this.p(g, 22, y, 0xeedd55)

    // pennant on top
    for (let y = 0; y < 5; y++) { this.p(g, 22, y, 0x6a4724) }
    this.p(g, 23, 1, 0xdd3333); this.p(g, 24, 1, 0xdd3333); this.p(g, 23, 2, 0xdd3333)

    g.generateTexture('hut-large', w, h); g.destroy()
  }

  private genDeployBuilding() {
    const g = this.make.graphics()
    const w = 32, h = 36

    for (let x = 4; x < 28; x++) { this.p(g, x, 34, 0x2d4f3c, 0.3); this.p(g, x, 35, 0x2d4f3c, 0.15) }

    // metallic walls
    for (let y = 16; y < 33; y++) for (let x = 6; x < 26; x++) {
      const c = (x + y) % 3 === 0 ? 0xc0ccd8 : 0xb4c0cc
      this.p(g, x, y, c)
    }
    for (let y = 16; y < 33; y++) { this.p(g, 5, y, 0x8899aa); this.p(g, 26, y, 0x8899aa) }
    for (let x = 5; x <= 26; x++) this.p(g, x, 33, 0x8899aa)

    // blue windows (server-like)
    for (let y = 19; y < 24; y++) for (let x = 8; x < 14; x++) this.p(g, x, y, 0x3388ff)
    for (let y = 19; y < 24; y++) for (let x = 18; x < 24; x++) this.p(g, x, y, 0x3388ff)
    // window scanlines
    for (let y = 20; y < 24; y += 2) {
      for (let x = 8; x < 14; x++) this.p(g, x, y, 0x2266dd)
      for (let x = 18; x < 24; x++) this.p(g, x, y, 0x2266dd)
    }

    // door
    for (let y = 26; y < 33; y++) for (let x = 13; x < 19; x++) this.p(g, x, y, 0x556677)
    this.p(g, 14, 29, 0x88aacc)

    // blue roof
    for (let row = 0; row < 14; row++) {
      const left = 16 - row - 1
      const right = 16 + row + 1
      for (let x = Math.max(0, left); x <= Math.min(w - 1, right); x++) {
        this.p(g, x, 2 + row, row % 3 === 0 ? 0x5599cc : 0x4488bb)
      }
    }

    // antenna + signal light
    for (let y = 0; y < 4; y++) this.p(g, 16, y, 0x888888)
    this.p(g, 16, 0, 0xffaa00)
    this.p(g, 15, 0, 0xffcc44)
    this.p(g, 17, 0, 0xffcc44)

    g.generateTexture('deploy-building', w, h); g.destroy()
  }

  private genAgents() {
    const configs = [
      { key: 'agent-blue', body: 0x3366cc, hair: 0x332211 },
      { key: 'agent-red', body: 0xcc3333, hair: 0x553311 },
      { key: 'agent-green', body: 0x339944, hair: 0x222222 },
      { key: 'agent-purple', body: 0x7744aa, hair: 0x664422 },
      { key: 'agent-orange', body: 0xdd8833, hair: 0x331111 },
    ]
    for (const cfg of configs) {
      const g = this.make.graphics()
      // head
      for (let y = 0; y < 4; y++) for (let x = 2; x < 7; x++) this.p(g, x, y, 0xffcc99)
      // hair
      for (let x = 2; x < 7; x++) this.p(g, x, 0, cfg.hair)
      this.p(g, 2, 1, cfg.hair)
      // eyes
      this.p(g, 3, 2, 0x222222); this.p(g, 5, 2, 0x222222)
      // mouth
      this.p(g, 4, 3, 0xcc8866)
      // body
      for (let y = 4; y < 9; y++) for (let x = 1; x < 8; x++) this.p(g, x, y, cfg.body)
      // arms
      for (let y = 5; y < 8; y++) { this.p(g, 0, y, Phaser.Display.Color.IntegerToColor(cfg.body).darken(10).color); this.p(g, 8, y, Phaser.Display.Color.IntegerToColor(cfg.body).darken(10).color) }
      // hands
      this.p(g, 0, 8, 0xffcc99); this.p(g, 8, 8, 0xffcc99)
      // legs
      for (let y = 9; y < 12; y++) { this.p(g, 2, y, 0x3355aa); this.p(g, 3, y, 0x3355aa); this.p(g, 5, y, 0x3355aa); this.p(g, 6, y, 0x3355aa) }
      // shoes
      this.p(g, 2, 12, 0x664422); this.p(g, 3, 12, 0x664422); this.p(g, 5, 12, 0x664422); this.p(g, 6, 12, 0x664422)
      g.generateTexture(cfg.key, 9, 13); g.destroy()
    }
  }

  private genDecor() {
    // hay bale
    let g = this.make.graphics()
    for (let y = 2; y < 10; y++) for (let x = 1; x < 11; x++) {
      const d = Math.sqrt((x - 6) ** 2 + (y - 6) ** 2)
      if (d < 5) this.p(g, x, y, d < 2 ? 0xeedd77 : d < 3.5 ? 0xddcc55 : 0xccaa44)
    }
    for (let x = 3; x < 9; x++) this.p(g, x, 1, 0xddbb55)
    g.generateTexture('hay', 12, 12); g.destroy()

    // wooden crate
    g = this.make.graphics()
    for (let y = 0; y < 10; y++) for (let x = 0; x < 10; x++) this.p(g, x, y, (x + y) % 3 === 0 ? 0x8b6914 : 0xa07d1c)
    for (let x = 0; x < 10; x++) { this.p(g, x, 0, 0x6a5010); this.p(g, x, 9, 0x6a5010); this.p(g, x, 5, 0x6a5010) }
    for (let y = 0; y < 10; y++) { this.p(g, 0, y, 0x6a5010); this.p(g, 9, y, 0x6a5010); this.p(g, 5, y, 0x6a5010) }
    g.generateTexture('crate', 10, 10); g.destroy()

    // well
    g = this.make.graphics()
    // base stones
    for (let y = 6; y < 14; y++) for (let x = 2; x < 14; x++) {
      this.p(g, x, y, (x + y) % 3 === 0 ? 0x999999 : 0x888888)
    }
    // water inside
    for (let y = 8; y < 12; y++) for (let x = 5; x < 11; x++) this.p(g, x, y, 0x5599dd)
    this.p(g, 6, 9, 0x77bbee) // highlight
    // supports
    for (let y = 2; y < 8; y++) { this.p(g, 3, y, 0x6a4724); this.p(g, 12, y, 0x6a4724) }
    // crossbar
    for (let x = 3; x <= 12; x++) this.p(g, x, 2, 0x6a4724)
    // rope + bucket
    this.p(g, 8, 3, 0x8b7355); this.p(g, 8, 4, 0x8b7355); this.p(g, 8, 5, 0x8b7355)
    this.p(g, 7, 6, 0x555555); this.p(g, 8, 6, 0x555555); this.p(g, 9, 6, 0x555555)
    g.generateTexture('well', 16, 16); g.destroy()

    // fence
    g = this.make.graphics()
    for (let x = 0; x < 12; x++) { this.p(g, x, 3, 0x8b7355); this.p(g, x, 6, 0x8b7355) }
    for (let y = 1; y < 9; y++) { this.p(g, 0, y, 0xa08868); this.p(g, 6, y, 0xa08868); this.p(g, 11, y, 0xa08868) }
    this.p(g, 0, 0, 0xb09978); this.p(g, 6, 0, 0xb09978); this.p(g, 11, 0, 0xb09978)
    g.generateTexture('fence', 12, 9); g.destroy()

    // sign
    g = this.make.graphics()
    for (let y = 6; y < 12; y++) this.p(g, 4, y, 0x6a4724)
    for (let y = 1; y < 6; y++) for (let x = 0; x < 8; x++) this.p(g, x, y, 0xb8944a)
    for (let x = 0; x < 8; x++) { this.p(g, x, 1, 0xa07830); this.p(g, x, 5, 0xa07830) }
    // text lines
    for (let x = 1; x < 7; x++) this.p(g, x, 3, 0x6a4724)
    for (let x = 1; x < 5; x++) this.p(g, x, 4, 0x6a4724)
    g.generateTexture('sign', 8, 12); g.destroy()

    // flowers
    const flowers = [
      { key: 'flower-red', c: 0xff4444 },
      { key: 'flower-yellow', c: 0xffdd44 },
      { key: 'flower-purple', c: 0xbb44ff },
      { key: 'flower-white', c: 0xffffff },
      { key: 'flower-pink', c: 0xff88aa },
    ]
    for (const f of flowers) {
      g = this.make.graphics()
      this.p(g, 2, 4, 0x44aa44); this.p(g, 2, 5, 0x44aa44); this.p(g, 2, 6, 0x44aa44)
      this.p(g, 1, 5, 0x55bb55) // leaf
      this.p(g, 2, 2, f.c); this.p(g, 1, 3, f.c); this.p(g, 3, 3, f.c); this.p(g, 2, 3, 0xffee44)
      this.p(g, 2, 1, f.c)
      g.generateTexture(f.key, 5, 7); g.destroy()
    }

    // rock
    g = this.make.graphics()
    for (let y = 2; y < 8; y++) for (let x = 1; x < 9; x++) {
      const d = Math.abs(x - 5) + Math.abs(y - 5)
      if (d < 5) this.p(g, x, y, d < 2 ? 0xaaaaaa : d < 3 ? 0x999999 : 0x888888)
    }
    this.p(g, 3, 3, 0xbbbbbb) // highlight
    g.generateTexture('rock', 10, 10); g.destroy()

    // lamp
    g = this.make.graphics()
    for (let y = 4; y < 12; y++) this.p(g, 3, y, 0x6a4724)
    for (let x = 1; x < 6; x++) this.p(g, x, 3, 0x555555)
    for (let x = 2; x < 5; x++) this.p(g, x, 2, 0x555555)
    this.p(g, 3, 1, 0xffee88); this.p(g, 2, 1, 0xffdd66); this.p(g, 4, 1, 0xffdd66)
    this.p(g, 3, 0, 0xffee88)
    g.generateTexture('lamp', 7, 12); g.destroy()

    // bush
    g = this.make.graphics()
    for (let y = 3; y < 9; y++) for (let x = 1; x < 11; x++) {
      const d = Math.sqrt((x - 6) ** 2 + ((y - 6) * 1.5) ** 2)
      if (d < 5) this.p(g, x, y, d < 2 ? 0x55cc66 : d < 3.5 ? 0x44aa55 : 0x3a8a42)
    }
    g.generateTexture('bush', 12, 10); g.destroy()

    // garden plot (tilled soil with crops)
    g = this.make.graphics()
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
      this.p(g, x, y, (x + y) % 2 === 0 ? 0x7a5533 : 0x6a4422)
    }
    // crop rows
    for (let row = 0; row < 4; row++) {
      const ry = 2 + row * 4
      for (let x = 2; x < 14; x += 3) {
        this.p(g, x, ry, 0x44aa44); this.p(g, x, ry - 1, 0x55cc55)
        this.p(g, x + 1, ry, 0x44aa44)
      }
    }
    g.generateTexture('garden', 16, 16); g.destroy()

    // pond
    g = this.make.graphics()
    for (let y = 0; y < 20; y++) for (let x = 0; x < 28; x++) {
      const cx = 14, cy = 10
      const d = Math.sqrt(((x - cx) / 14) ** 2 + ((y - cy) / 10) ** 2)
      if (d < 1) {
        let c = 0x5aaade
        if (d > 0.85) c = 0x4a99cc
        else if (d > 0.6) c = 0x55aadd
        else if (d < 0.3) c = 0x77ccee
        this.p(g, x, y, c)
      }
    }
    g.generateTexture('pond', 28, 20); g.destroy()
  }

  private genGlow() {
    const g = this.make.graphics()
    for (let y = 0; y < 24; y++) for (let x = 0; x < 24; x++) {
      const d = Math.sqrt((x - 12) ** 2 + (y - 12) ** 2)
      if (d < 12) g.fillStyle(0x7dd3fc, 0.4 * (1 - d / 12)).fillRect(x, y, 1, 1)
    }
    g.generateTexture('glow', 24, 24); g.destroy()
  }
}
