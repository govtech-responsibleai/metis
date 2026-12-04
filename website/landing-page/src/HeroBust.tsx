import { useEffect, useRef } from "react"
import { Canvas, useFrame, useThree } from "@react-three/fiber"
import { useGLTF } from "@react-three/drei"
import type { Group } from "three"
import * as THREE from "three"

const MODEL_PATH = `${import.meta.env.BASE_URL}metis.glb`
const BASE_ROTATION = -0.05
const LERP_SPEED = 0.06

function BustModel() {
  const gltf = useGLTF(MODEL_PATH)
  const groupRef = useRef<Group>(null)
  const reducedMotion = useRef(
    matchMedia("(prefers-reduced-motion: reduce)").matches,
  )
  const target = useRef({ rotY: BASE_ROTATION, posY: -0.05, scale: 1.79 })
  const current = useRef({ rotY: BASE_ROTATION, posY: -0.05, scale: 1.79 })
  const time = useRef(0)
  const { size } = useThree()

  useEffect(() => {
    gltf.scene.traverse((child) => {
      if ((child as THREE.Mesh).isMesh) {
        const mesh = child as THREE.Mesh
        if (mesh.material instanceof THREE.MeshStandardMaterial) {
          mesh.material.envMapIntensity = 0.4
          mesh.material.roughness = 0.65
          mesh.material.needsUpdate = true
        }
      }
    })
  }, [gltf.scene])

  useFrame((_, delta) => {
    if (!groupRef.current) return
    time.current += delta

    const heroEl = document.querySelector(".hero") as HTMLElement | null
    const heroH = heroEl?.offsetHeight ?? window.innerHeight
    const progress = Math.min(1, Math.max(0, window.scrollY / heroH))

    if (reducedMotion.current) {
      groupRef.current.rotation.y = BASE_ROTATION
      groupRef.current.position.y = target.current.posY
      return
    }

    const idleFloat = Math.sin(time.current * 0.8) * 0.012

    target.current.rotY = BASE_ROTATION + progress * Math.PI * 0.5
    target.current.posY = -0.05 - progress * 0.25 + idleFloat
    target.current.scale = 1.79 - progress * 0.11

    current.current.rotY +=
      (target.current.rotY - current.current.rotY) * LERP_SPEED
    current.current.posY +=
      (target.current.posY - current.current.posY) * LERP_SPEED
    current.current.scale +=
      (target.current.scale - current.current.scale) * LERP_SPEED

    groupRef.current.rotation.y = current.current.rotY
    groupRef.current.position.y = current.current.posY

    const s = current.current.scale
    groupRef.current.scale.set(s, s, s)
  })

  const responsiveScale = size.width < 500 ? 1.45 : 1.79

  return (
    <group
      ref={groupRef}
      position={[0.1, -0.05, 0]}
      scale={responsiveScale}
    >
      <primitive object={gltf.scene} />
    </group>
  )
}

useGLTF.preload(MODEL_PATH)

export default function HeroBustCanvas() {
  return (
    <Canvas
      camera={{ position: [0, 0.6, 3.6], fov: 36 }}
      dpr={[1, 2]}
      gl={{ antialias: true, alpha: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.1 }}
      style={{ pointerEvents: "none", width: "100%", height: "100%" }}
    >
      {/* Scene lighting — WebGL uniforms, not UI tokens */}
      <ambientLight intensity={0.5} color="#FFF8F0" />
      <directionalLight
        position={[4, 6, 5]}
        intensity={2.8}
        color="#FFF0E0"
        castShadow={false}
      />
      <directionalLight
        position={[-4, 3, -1]}
        intensity={0.7}
        color="#D8D0E8"
      />
      <directionalLight
        position={[0, -2, 4]}
        intensity={0.4}
        color="#F6D6CB"
      />
      <directionalLight
        position={[2, 0, -3]}
        intensity={0.3}
        color="#E8DCC8"
      />
      <BustModel />
    </Canvas>
  )
}
