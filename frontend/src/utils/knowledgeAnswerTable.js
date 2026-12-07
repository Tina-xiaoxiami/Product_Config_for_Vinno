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
  const durationsByBattery = new Map()
  for (const block of blocks.filter(isRuntimeTable)) {
    const batteryColumn = block.columns.indexOf('电池')
    const durationColumn = block.columns.findIndex(column => runtimeDurationColumns.includes(column))
    for (const row of block.rows) {
      const battery = row[batteryColumn]?.toUpperCase()
      const duration = row[durationColumn]?.match(/^(\d+(?:\.\d+)?)\s*分钟$/)
      if (!/^V\d+BAT$/.test(battery || '') || !duration) continue
      if (!durationsByBattery.has(battery)) durationsByBattery.set(battery, new Set())
      durationsByBattery.get(battery).add(Number(duration[1]))
    }
  }
  return Array.from(durationsByBattery, ([battery, durations]) =>
    `${battery} 实测 ${[...durations].sort((a, b) => a - b).join('、')} 分钟`).join(' · ')
}
