import { defineCheck } from 'orca/testing'
export default defineCheck({
  empty: { results: { 'workspace.readContext': null } },
  remote: { results: {
    'workspace.readContext': { workspaceId: 'remote', displayName: 'Remote', branch: '', terminals: [] },
    'workspace.list': { workspaces: [], truncated: false }
  } }
})
