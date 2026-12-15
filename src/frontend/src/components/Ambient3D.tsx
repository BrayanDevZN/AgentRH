import { useRef } from "react"
import { Canvas, useFrame } from "@react-three/fiber"
import { Float, Sparkles } from "@react-three/drei"
import type { Group, Mesh } from "three"

type Kind = "icosa" | "octa" | "torus" | "knot" | "dodeca" | "box"
type Piece = { kind: Kind; position: [number, number, number]; size: number; color: string; spin: number; wire?: boolean }

const PIECES: Piece[] = [
  { kind: "icosa", position: [-6.2, 2.6, -2], size: 1.1, color: "#f0489b", spin: 0.25 },
  { kind: "torus", position: [6.4, 2.2, -3], size: 1, color: "#8b5cf6", spin: 0.35 },
  { kind: "octa", position: [-5.2, -2.6, -1], size: 0.8, color: "#4fd8e6", spin: 0.4, wire: true },
  { kind: "knot", position: [5.6, -2.4, -2], size: 0.7, color: "#ffb64d", spin: 0.3 },
  { kind: "dodeca", position: [0.5, 3.6, -5], size: 0.9, color: "#4fd8e6", spin: 0.2, wire: true },
  { kind: "box", position: [-1.2, -3.6, -4], size: 0.9, color: "#8b5cf6", spin: 0.28, wire: true },
  { kind: "icosa", position: [3.2, 0.2, -7], size: 1.6, color: "#8b5cf6", spin: 0.12, wire: true },
  { kind: "torus", position: [-3.4, 0.6, -8], size: 1.4, color: "#f0489b", spin: 0.15, wire: true },
]

function Geometry({ kind, size }: { kind: Kind; size: number }) {
  switch (kind) {
    case "icosa": return <icosahedronGeometry args={[size, 1]} />
    case "octa": return <octahedronGeometry args={[size]} />
    case "torus": return <torusGeometry args={[size, size * 0.3, 20, 56]} />
    case "knot": return <torusKnotGeometry args={[size, size * 0.3, 96, 16]} />
    case "dodeca": return <dodecahedronGeometry args={[size]} />
    case "box": return <boxGeometry args={[size * 1.4, size * 1.4, size * 1.4]} />
  }
}

function Shape({ piece }: { piece: Piece }) {
  const mesh = useRef<Mesh>(null)
  useFrame((_, delta) => {
    if (!mesh.current) return
    mesh.current.rotation.x += delta * piece.spin
    mesh.current.rotation.y += delta * piece.spin * 1.3
  })
  return (
    <Float speed={1.4 + piece.spin * 2} rotationIntensity={0.4} floatIntensity={1.6} position={piece.position}>
      <mesh ref={mesh}>
        <Geometry kind={piece.kind} size={piece.size} />
        {piece.wire ? (
          <meshBasicMaterial color={piece.color} wireframe transparent opacity={0.55} />
        ) : (
          <meshStandardMaterial color={piece.color} roughness={0.25} metalness={0.7} transparent opacity={0.85} />
        )}
      </mesh>
    </Float>
  )
}

/** Move a câmera com o cursor e a rolagem da página: o fundo parece ter profundidade. */
function Rig() {
  const group = useRef<Group>(null)
  useFrame((state, delta) => {
    const k = Math.min(1, delta * 2.5)
    state.camera.position.x += (state.pointer.x * 1.2 - state.camera.position.x) * k
    state.camera.position.y += (state.pointer.y * 0.8 - state.camera.position.y) * k
    state.camera.lookAt(0, 0, 0)
    if (group.current) group.current.position.y += (window.scrollY * 0.004 - group.current.position.y) * k
  })
  return (
    <group ref={group}>
      {PIECES.map((piece, index) => (
        <Shape key={index} piece={piece} />
      ))}
    </group>
  )
}

/** Fundo 3D do app inteiro: formas flutuando atrás do conteúdo. Fica sempre sem interação e sem pegar cliques. */
export default function Ambient3D() {
  return (
    <div className="pointer-events-none fixed inset-0 z-[-1] motion-reduce:hidden" aria-hidden="true">
      <Canvas
        eventSource={document.body}
        eventPrefix="client"
        camera={{ position: [0, 0, 9], fov: 50 }}
        dpr={[1, 1.5]}
        gl={{ alpha: true, antialias: true, powerPreference: "low-power" }}
      >
        <ambientLight intensity={1.2} />
        <directionalLight position={[4, 5, 5]} intensity={2} />
        <pointLight position={[-6, -3, 3]} intensity={30} color="#4fd8e6" />
        <pointLight position={[6, 2, 2]} intensity={26} color="#f0489b" />
        <Sparkles count={60} scale={[16, 9, 6]} size={2.5} speed={0.3} color="#ffffff" opacity={0.6} />
        <Rig />
      </Canvas>
    </div>
  )
}
