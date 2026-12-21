import { Component, type ReactNode } from "react"

/** O 3D é só enfeite: sem WebGL (ou se a cena falhar), ele some e a página continua funcionando. */
export class Safe3D extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown) {
    console.warn("Cena 3D desligada:", error)
  }

  render() {
    return this.state.failed ? null : this.props.children
  }
}
