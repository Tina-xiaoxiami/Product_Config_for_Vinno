// Working values may already include drafts after a reload; keep their baseline.
export function draftBaseline(change, fallback) {
  return change && Object.hasOwn(change, 'oldValue') ? change.oldValue : fallback
}

export function draftWorkingValue(change, fallback) {
  return change && Object.hasOwn(change, 'newValue') ? change.newValue : fallback
}

export function updateDraftStats(stats, previousType, nextType) {
  const result = { ...stats }
  if (previousType) {
    result.total = Math.max(0, result.total - 1)
    result[previousType] = Math.max(0, (result[previousType] || 0) - 1)
  }
  if (nextType) {
    result.total += 1
    result[nextType] = (result[nextType] || 0) + 1
  }
  return result
}

// 每个写入器只用于一次确认中的同一批次、同一行。保留各单元格的
// 操作队列，合并同一轮就绪的请求；被上次编辑阻塞的格子稍后单独发送。
export function createRowDraftWriter(postRow) {
  let pending = []
  async function flush() {
    const cells = pending
    pending = []
    try {
      const results = await postRow(cells.map(cell => cell.payload))
      if (!Array.isArray(results) || results.length !== cells.length) {
        throw new Error('批量保存返回的配置数量不一致')
      }
      cells.forEach((cell, index) => cell.resolve(results[index]))
    } catch (error) {
      cells.forEach(cell => cell.reject(error))
    }
  }
  return payload => new Promise((resolve, reject) => {
    pending.push({ payload, resolve, reject })
    if (pending.length === 1) queueMicrotask(flush)
  })
}
