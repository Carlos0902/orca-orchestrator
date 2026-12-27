import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import type { State, Usage } from './protocol'

test('start once, refresh shows new usage without reassigning', async () => {
  const usage: Usage = {
    helium: { eligible: true, installed: true, weekly: 5, source: 'agy' },
    flash: { eligible: true, installed: true, weekly: 59, source: 'orca' }
  }
  const state: State = { name: 'Example', id: 'one', snapshot: { coordinator: 'Codex', usage, binding: null } }
  const actions: string[] = []
  const host = mockHost({ requests: {
    'route.read': ({ action, expected }) => {
      actions.push(action)
      if (action === 'start') {
        assert.equal(expected, 'one')
        state.snapshot!.binding = { assistant: 'helium', model: 'gemini-helium-high', created: 1700000000, usage }
      }
      if (action === 'refresh') state.snapshot!.usage = { ...usage, flash: { ...usage.flash, weekly: 1 } }
      return state
    }
  } })
  const view = await mount(panel, { host })
  await view.press({ text: '按周用量绑定助手' })
  assert.equal(view.find({ text: '按周用量绑定助手' }), null)
  await view.press({ text: '刷新用量' })
  assert(JSON.stringify(view.tree()).includes('已固定'))
  assert(JSON.stringify(view.tree()).includes('1%'))
  assert.deepEqual(actions, ['status', 'start', 'refresh'])
  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})
