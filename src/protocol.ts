export type Assistant = 'flash' | 'helium'
export type Reading = {
  weekly?: number
  session?: number
  monthly?: number
  at?: number
  reset?: number | null
  eligible: boolean
  installed: boolean
  source: 'orca' | 'agy' | 'snapshot'
}
export type Usage = Record<Assistant, Reading>
export type Snapshot = {
  coordinator: string
  usage: Usage
  binding: { assistant: Assistant; created: number; model: string; usage: Usage } | null
}
export type State = { name: string; id: string; snapshot?: Snapshot; message?: string }
export type Action = 'status' | 'refresh' | 'start'

declare module 'orca' {
  interface PluginRequests {
    'route.read': { input: { action: Action; expected?: string }; output: State }
  }
  interface PluginPanelEvents {
    'route.bound': { id: string }
  }
}
