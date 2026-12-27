import {
  atom, Badge, Box, Button, Collapsible, Heading, on, plugin, Progress,
  read, Row, set, Stack, Text, type PanelContext
} from 'orca'
import type { Action, Assistant, Reading, State } from './protocol'

const state = atom<State | null>(null)
const busy = atom(false)
const names = { flash: 'DeepSeek V4.1 Flash', helium: 'Gemini Helium High' }
const sources = { orca: 'Orca 记录', agy: 'Gemini 查询', snapshot: '绑定时查询' }
let serial = 0

async function load(action: Action = 'status') {
  const ticket = ++serial
  const expected = read(state)?.id
  set(busy, true)
  try {
    const data = await plugin.request('route.read', expected ? { action, expected } : { action })
    if (ticket === serial) set(state, data)
  } catch {
    if (ticket === serial) set(state, { id: '', name: '', message: '无法连接本机调度器，请重试。' })
  } finally {
    if (ticket === serial) set(busy, false)
  }
}

export function setup(ctx: PanelContext) {
  let focused: string | undefined
  ctx.subscriptions.push(on('workspace.changed', ({ context }) => {
    if (focused === context?.workspaceId) return
    focused = context?.workspaceId
    set(state, null)
    void load()
  }))
  ctx.subscriptions.push(plugin.on('route.bound', ({ id }) => {
    if (!read(state) || id === read(state)?.id) void load()
  }))
  void load()
  return () => { ++serial }
}

function pct(x?: number) {
  return x === undefined ? '暂无数据' : String(Number(x.toFixed(2))) + '%'
}
function date(seconds?: number | null) {
  if (!seconds) return '未知'
  const d = new Date(seconds * 1000)
  const two = (a: number) => String(a).padStart(2, '0')
  return (d.getMonth() + 1) + '/' + two(d.getDate()) + ' ' + two(d.getHours()) + ':' + two(d.getMinutes())
}

function Meter({ agent, row, active }: { agent: Assistant; row: Reading; active: boolean }) {
  const provider = agent === 'flash' ? 'OpenCode Go' : 'Antigravity'
  return (
    <Box border={active ? 'accent' : true} padding="md" radius="lg" gap="sm">
      <Row justify="between" align="center" wrap>
        <Text size="xs" muted>{provider}</Text>
        {active && <Badge tone="accent">本项目</Badge>}
      </Row>
      <Row justify="between" align="center" wrap>
        <Text weight="semibold">{names[agent]}</Text>
        <Text weight="semibold" tone={row.eligible ? 'accent' : 'warning'}>{pct(row.weekly)}</Text>
      </Row>
      {row.weekly !== undefined && <Progress label={provider + ' 周用量'} labelHidden value={row.weekly} />}
      {!row.eligible && <Text tone="warning" size="xs">
        {!row.installed ? '未检测到 CLI' : row.weekly === undefined ? '请刷新用量' : '额度已用尽'}
      </Text>}
      <Row justify="between" wrap>
        <Text muted size="xs">5 小时已用 {pct(row.session)}</Text>
        {row.monthly !== undefined && <Text muted size="xs">月已用 {pct(row.monthly)}</Text>}
      </Row>
      <Text muted size="xs">{sources[row.source]} · {date(row.at)}</Text>
    </Box>
  )
}

export default function Panel() {
  const view = read(state)
  const loading = read(busy)
  const data = view?.snapshot
  const binding = data?.binding
  const selected = binding?.assistant
  return (
    <Stack gap="md">
      <Row align="center" justify="between" wrap>
        <Heading>{view?.name || '项目助手'}</Heading>
        <Button size="sm" icon="refresh" variant="ghost" disabled={loading}
                onPress={() => load('refresh')}>{loading ? '查询中' : '刷新用量'}</Button>
      </Row>
      {view?.message && <Text tone="warning">{view.message}</Text>}
      {!view && <Text muted>正在读取项目…</Text>}
      {data && <Stack gap="md">
        <Box background="muted" radius="lg" padding="md" gap="sm">
          <Row align="center" justify="between">
            <Text muted size="xs">主控</Text>
            <Text weight="semibold">Codex</Text>
          </Row>
          <Row align="center" justify="between" wrap>
            <Text muted size="xs">项目助手</Text>
            <Text weight="semibold">{selected ? names[selected] : '待绑定'}</Text>
          </Row>
          {binding ? <Row align="center" justify="between" wrap>
            <Badge tone="success">已固定</Badge>
            <Text muted size="xs">{date(binding.created)} 选定</Text>
          </Row> : <Button size="sm" icon="link" disabled={loading}
                           onPress={() => load('start')}>按周用量绑定助手</Button>}
        </Box>
        <Stack gap="xs">
          <Heading level={3}>周额度已用</Heading>
          <Text muted size="xs">首次选择用量较低的一方。刷新或跨周均保留原助手。</Text>
        </Stack>
        <Meter agent="helium" row={data.usage.helium} active={selected === 'helium'} />
        <Meter agent="flash" row={data.usage.flash} active={selected === 'flash'} />
        <Collapsible title="选择依据与重置时间">
          <Stack gap="sm">
            {binding && <Text size="sm">选定时 · Helium {pct(binding.usage.helium.weekly)} ｜ Flash {pct(binding.usage.flash.weekly)}</Text>}
            <Text size="xs">Gemini 周重置 · {date(data.usage.helium.reset)}</Text>
            <Text size="xs">OpenCode Go 周重置 · {date(data.usage.flash.reset)}</Text>
            <Text muted size="xs">Gemini 系列共用周额度。用量相同时优先 Flash，首次选取跳过缺少周数据或额度已用尽的助手。</Text>
            <Text muted size="xs">刷新会重新读取 Orca 最新记录并查询 Gemini。Orca 记录时间为用量发生变化的时间。</Text>
          </Stack>
        </Collapsible>
      </Stack>}
    </Stack>
  )
}
