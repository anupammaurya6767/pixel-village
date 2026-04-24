// src/game/PhaserGame.tsx
import { useEffect, useRef } from 'react'
import * as Phaser from 'phaser'
import PreloadScene from './scenes/PreloadScene'
import VillageScene from './scenes/VillageScene'
 
export default function PhaserGame() {
  const containerRef = useRef<HTMLDivElement>(null)
  const gameRef = useRef<Phaser.Game | null>(null)
 
  useEffect(() => {
    if (gameRef.current || !containerRef.current) return  // StrictMode guard
 
    gameRef.current = new Phaser.Game({
      type: Phaser.AUTO,
      parent: containerRef.current,
      width: 1280,
      height: 720,
      backgroundColor: '#2d5a27',      // Dark grass fallback color
      scene: [PreloadScene, VillageScene],
      scale: { mode: Phaser.Scale.RESIZE, autoCenter: Phaser.Scale.CENTER_BOTH },
      pixelArt: true,           // Crisp pixel rendering — essential!
    })
 
    return () => { gameRef.current?.destroy(true); gameRef.current = null }
  }, [])
 
  return <div ref={containerRef} className="w-full h-full" />
}
