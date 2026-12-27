import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { attach } from './worker'

test('follows the local project, rejects stale starts and ignores remote workspaces', async () => {
  const host = mockHost({ results: {
    'workspace.readContext': { workspaceId: 'a', displayName: 'A', branch: '', terminals: [] },
    'workspace.list': { workspaces: [
      { id: 'a', kind: 'folder', projectId: 'one', hostId: 'local', name: 'A', path: '/a', branch: null },
      { id: 'b', kind: 'folder', projectId: 'two', hostId: 'local', name: 'B', path: '/b', branch: null },
      { id: 'c', kind: 'folder', projectId: 'ssh', hostId: 'ssh:host', name: 'C', path: '/c', branch: null }
    ], truncated: false }
  } })
  const calls: string[] = []
  const worker = await mountWorker({ default: orca => attach(orca, async (action, id) => {
    calls.push(action + ' ' + id)
    const row = { installed: true, eligible: true, source: 'orca' as const, weekly: 5 }
    return { coordinator: 'Codex', binding: null, usage: { helium: row, flash: row } }
  }) }, { host })
  await worker.request('route.read', { action: 'status' })
  await worker.request('route.read', { action: 'refresh' })
  await worker.request('route.read', { action: 'start', expected: 'two' })
  for (const id of ['b', 'c']) {
    await worker.emit('workspace.created', { workspaceId: id, kind: 'folder', branch: '', path: '/' + id })
  }
  assert.deepEqual(calls, ['status one', 'refresh one', 'start two'])
  assert.deepEqual(worker.refusals, [])
  await worker.deactivate()
})
