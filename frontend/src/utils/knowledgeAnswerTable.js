// Read only pipe tables. Other text, including HTML, stays literal.
function cells(line) {
  const trimmed = line.trim()
  if (!trimmed.startsWith('|') || !trimmed.endsWith('|')) return null
  return trimmed.slice(1, -1).split(/(?<!\\)\|/).map(cell => cell.trim().replaceAll('\\|', '|'))
}

export function answerBlocks(value) {
  const text = String(value ?? '').replace(/\r\n/g, '\n')
  const blocks = []
  const lines = text.split('\n')
  let start = 0
  for (let index = 0; index + 2 < lines.length; index += 1) {
    const columns = cells(lines[index])
    const divider = cells(lines[index + 1])
    if (!columns?.length || !columns.every(Boolean) || divider?.length !== columns.length
      || !divider.every(cell => /^:?-{3,}:?$/.test(cell))) continue
    const rows = []
    let end = index + 2
    while (end < lines.length) {
      const row = cells(lines[end])
      if (!row) break
      rows.push(row)
      end += 1
    }
    if (!rows.length || rows.some(row => row.length !== columns.length)) continue
    const preceding = lines.slice(start, index).join('\n').trim()
    if (preceding) blocks.push({ type: 'text', text: preceding })
    blocks.push({ type: 'table', columns, rows })
    start = end
    index = end - 1
  }
  const remaining = lines.slice(start).join('\n').trim()
  if (remaining) blocks.push({ type: 'text', text: start === 0 ? text : remaining })
  return blocks
}

export function compactAnswerBlocks(value) {
  const blocks = answerBlocks(value)
  const tableIndex = blocks.findIndex(isRuntimeTable)
  if (tableIndex < 0) return { blocks, context: [] }

  const context = blocks.slice(0, tableIndex)
  const body = blocks.slice(tableIndex).map(block => {
    if (!isRuntimeTable(block)) return block
    const sourceColumn = block.columns.indexOf('原表行')
    if (sourceColumn < 0) return block
    const references = block.rows.map(row => row[sourceColumn]).filter(Boolean)
    if (references.length) context.push({ type: 'text', text: references.join(' · ') })
    const withoutSource = cells => cells.filter((_, index) => index !== sourceColumn)
    return { ...block, columns: withoutSource(block.columns), rows: block.rows.map(withoutSource) }
  })
  return { blocks: body, context }
}

const runtimeDurationColumns = ['实测时长', '实测']

function isRuntimeTable(block) {
  return block.type === 'table'
    && (block.columns.includes('原表行') || (block.columns.includes('电池') && block.columns.includes('模式')))
    && runtimeDurationColumns.some(column => block.columns.includes(column))
}

export function runtimeAnswerPreview(blocks) {
  const probesByBattery = new Map()
  for (const block of blocks.filter(isRuntimeTable)) {
    const batteryColumn = block.columns.indexOf('电池')
    const probeColumn = block.columns.indexOf('探头')
    const modeColumn = block.columns.indexOf('模式')
    const conditionsColumn = block.columns.indexOf('测试条件')
    const durationColumn = block.columns.findIndex(column => runtimeDurationColumns.includes(column))
    for (const row of block.rows) {
      const battery = row[batteryColumn]?.toUpperCase()
      const probe = row[probeColumn]?.toUpperCase()
      const time = row[durationColumn]?.match(/^(\d+(?:\.\d+)?)\s*分钟$/)
      if (!/^V\d+BAT$/.test(battery || '') || !probe || probe === '无探头' || !/^B\s*(?:模式)?$/i.test(row[modeColumn] || '') || !time) continue
      const minutes = Number(time[1])
      const remaining = runtimeBatteryRemaining(row[conditionsColumn])
      if (!probesByBattery.has(battery)) probesByBattery.set(battery, new Map())
      const probes = probesByBattery.get(battery)
      if (!probes.has(probe)) probes.set(probe, new Map())
      const runs = probes.get(probe)
      if (!runs.has(minutes)) runs.set(minutes, new Set())
      if (remaining !== null) runs.get(minutes).add(remaining)
    }
  }
  return Array.from(probesByBattery, ([battery, probes]) => {
    const results = Array.from(probes, ([probe, runs]) => {
      const times = Array.from(runs, ([minutes, remaining]) => {
        const label = Array.from(remaining, percent => `${percent}%`).join('、')
        return `${minutes} 分钟${label ? `（剩余 ${label}）` : ''}`
      })
      return `${probe} ${times.join('、')}`
    })
    return `${battery}（B 模式）${results.join(' · ')}`
  }).join(' / ')
}

function runtimeBatteryRemaining(conditions = '') {
  const match = conditions.match(/(?:关机余量|关机电量剩余|剩余电量)\s*(?:（原表值）|\(原表值\))?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*([%％])?/)
  if (!match) return null
  const value = Number(match[1])
  if (match[2]) return value <= 100 ? value : null
  return value <= 1 ? Number((value * 100).toFixed(6)) : null
}
