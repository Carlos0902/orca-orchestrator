import { execFile } from 'node:child_process'
import { isAbsolute, join } from 'node:path'
import { readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import type { OrcaWorkerApi } from 'orca/worker'
import type { Action, Snapshot, State } from './protocol'

// Install-time settings live outside the checkout. Never derive executables from a workspace.
const runtime = join(homedir(), '.orca', 'orchestrator', 'runtime.json')

function query(action: Action, id: string): Promise<Snapshot> {
  return new Promise((resolve, reject) => {
    const { python, skill } = JSON.parse(readFileSync(runtime, 'utf8'))
    if (!isAbsolute(python) || !isAbsolute(skill)) throw new Error('Invalid installation')
    const script = join(skill, 'scripts', 'routing.py')
    execFile(python, ['-I', '-B', '-S', '-X', 'utf8', script, action, '--project-id', id],
      { windowsHide: true, timeout: 22500, maxBuffer: 128 * 1024 },
      (error, output) => {
        if (error) return reject(new Error('Local routing failed'))
        try { resolve(JSON.parse(output)) } catch { reject(new Error('Invalid routing data')) }
      })
  })
}

export function attach(orca: OrcaWorkerApi, run = query): void {
  async function resolve(workspaceId?: string, path?: string) {
    if (!workspaceId) return null
    const { workspaces } = await orca.host.call('workspace.list')
    const row = workspaces.find(w => w.id === workspaceId)
    if (!row?.projectId || (row.hostId && row.hostId !== 'local') || (path && row.path !== path)) return null
    return { id: row.projectId, name: row.project || row.name }
  }

  orca.panels.handle('route.read', async (input): Promise<State> => {
    const current = await orca.host.call('workspace.readContext')
    const project = await resolve(current?.workspaceId)
    if (!project) return { name: '', id: '', message: '请选择本机 Orca 项目。' }
    const action = input?.action
    if (!['status', 'refresh', 'start'].includes(action)) throw new Error('Unknown action')
    if (action === 'start' && input.expected !== project.id)
      return { ...project, message: '项目已切换，请刷新后再绑定。' }
    try {
      return { ...project, snapshot: await run(action, project.id) }
    } catch {
      return { ...project, message: action === 'start'
        ? '未能绑定。请检查周用量和登录状态后重试。'
        : '无法读取调度数据。请按 README 运行 install.py 并检查 Python 环境。' }
    }
  })

  orca.events.on('workspace.created', async event => {
    // Resolve the event's workspace. Focus may still be on a different project.
    const project = await resolve(event.workspaceListId || event.workspaceId, event.path)
    if (!project) return
    try {
      await run('start', project.id)
      orca.panels.post('route.bound', { id: project.id })
    } catch {
      console.warn('Assistant unavailable at workspace creation. First Orchestrator use will retry.')
    }
  })
}

export default function activate(orca: OrcaWorkerApi): void {
  attach(orca)
}
