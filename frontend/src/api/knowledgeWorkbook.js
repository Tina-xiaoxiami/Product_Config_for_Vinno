import api from './index'

const url = '/knowledge/questions/workbook'

export const downloadQuestionWorkbook = filters => api.get(url, { params: filters, responseType: 'blob' })

function uploadWorkbook(action, file, fingerprint) {
  const form = new FormData()
  form.append('file', file)
  if (fingerprint) form.append('fingerprint', fingerprint)
  return api.post(`${url}/${action}`, form)
}

export const previewQuestionWorkbook = file => uploadWorkbook('preview', file)
export const saveQuestionWorkbook = (file, fingerprint) => uploadWorkbook('apply', file, fingerprint)
