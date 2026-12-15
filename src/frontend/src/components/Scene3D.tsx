import { useRef } from "react"
import { Canvas, useFrame } from "@react-three/fiber"
import { Float, MeshDistortMaterial, Sparkles } from "@react-three/drei"
import type { Group } from "three"

const ORCHID = "#f0489b"
const VIOLET = "#8b5cf6"
const AQUA = "#4fd8e6"
const AMBER = "#ffb64d"

/** Núcleo que gira e acompanha o cursor (parallax) com os satélites em órbita. */
function Core({ compact }: { compact: boolean }) {
  const root = useRef<Group>(null)
  const orbit = useRef<Group>(null)

  useFrame((state, delta) => {
    if (root.current) {
      // Suaviza a rotação em direção ao cursor.
      root.current.rotation.y += (state.pointer.x * 0.7 - root.current.rotation.y) * Math.min(1, delta * 3)
      root.current.rotation.x += (-state.pointer.y * 0.45 - root.current.rotation.x) * Math.min(1, delta * 3)
    }
    if (orbit.current) orbit.current.rotation.y += delta * 0.35
  })

  const scale = compact ? 0.75 : 1

  return (
    <group ref={root} scale={scale}>
      <Float speed={1.6} rotationIntensity={0.5} floatIntensity={1}>
        <mesh>
          <icosahedronGeometry args={[1.45, 8]} />
          <MeshDistortMaterial color={ORCHID} distort={0.42} speed={2} roughness={0.15} metalness={0.35} emissive={VIOLET} emissiveIntensity={0.25} />
        </mesh>
        <mesh rotation={[Math.PI / 2.4, 0, 0]}>
          <torusGeometry args={[2.25, 0.025, 16, 160]} />
          <meshBasicMaterial color={AQUA} transparent opacity={0.7} />
        </mesh>
        <mesh rotation={[Math.PI / 2.4, 0.6, 0.4]}>
          <torusGeometry args={[2.7, 0.018, 16, 160]} />
          <meshBasicMaterial color={AMBER} transparent opacity={0.5} />
        </mesh>
      </Float>

      <group ref={orbit}>
        <Float speed={2.2} rotationIntensity={1} floatIntensity={2}>
          <mesh position={[2.7, 0.9, 0]}>
            <torusKnotGeometry args={[0.32, 0.11, 128, 24]} />
            <meshStandardMaterial color={AQUA} roughness={0.15} metalness={0.85} />
          </mesh>
        </Float>
        <Float speed={1.8} rotationIntensity={1.2} floatIntensity={1.6}>
          <mesh position={[-2.6, -1, 0.6]}>
            <octahedronGeometry args={[0.5]} />
            <meshStandardMaterial color={AMBER} roughness={0.2} metalness={0.7} />
          </mesh>
        </Float>
        <Float speed={2.6} rotationIntensity={0.8} floatIntensity={2.2}>
          <mesh position={[-1.6, 1.9, -1]} rotation={[0.6, 0.4, 0]}>
            <torusGeometry args={[0.38, 0.1, 24, 64]} />
            <meshStandardMaterial color={VIOLET} roughness={0.2} metalness={0.8} />
          </mesh>
        </Float>
        <Float speed={2} rotationIntensity={1.4} floatIntensity={1.4}>
          <mesh position={[1.7, -1.8, 0.8]}>
            <dodecahedronGeometry args={[0.38]} />
            <meshStandardMaterial color={ORCHID} roughness={0.2} metalness={0.7} />
          </mesh>
        </Float>
      </group>
    </group>
  )
}

/** Cena 3D decorativa. `compact` serve para áreas pequenas (cartões de destaque). */
export default function Scene3D({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <div className={className} aria-hidden="true">
      <Canvas eventSource={document.body} eventPrefix="client" camera={{ position: [0, 0, 7.5], fov: 50 }} dpr={[1, 1.75]} gl={{ alpha: true, antialias: true }}>
        <ambientLight intensity={1.1} />
        <directionalLight position={[4, 5, 5]} intensity={2.4} />
        <pointLight position={[-5, -3, 2]} intensity={30} color={AQUA} />
        <pointLight position={[5, -2, -3]} intensity={26} color={ORCHID} />
        <pointLight position={[0, 4, 3]} intensity={14} color={AMBER} />
        <Sparkles count={compact ? 30 : 70} scale={[9, 6, 4]} size={3} speed={0.4} color="#ffffff" opacity={0.7} />
        <Core compact={compact} />
      </Canvas>
    </div>
  )
}
