import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

export async function fetchCrossModuleSnapshot(): Promise<any> {
  const response = await request('/api/_cross/snapshot')
  if (!response.ok) throw new Error('跨模块快照读取失败')
  return await response.json()
}

export async function executeDataFlow(
  flowName: string,
  params: string | null = null,
): Promise<any> {
  const response = await request('/api/_cross/dataflow', {
    method: 'POST',
    body: JSON.stringify({ action: flowName, remark: params || '' }),
  })
  return await response.json()
}

// ── 场地改场与预定回执 ──

export type VenueChange = {
  id: number
  status: string
  通知编号: string
  赛程单号: string
  比赛日期: string
  原场地: string
  候选场地: string
  原通知办理状态?: string
  当前办理动作: string
  可用动作: string[]
  原场地释放时间: string
  候选场地生效时间: string
  回执编号: string
  冲突提示?: string
  [field: string]: unknown
}

export type VenueBooking = {
  id: number
  status: string
  回单号: string
  场地名称: string
  预定日期: string
  关联赛程: string
  用途: string
  冲突提示: string
  可执行动作: string
  [field: string]: unknown
}

async function readJson(response: Response): Promise<any> {
  const payload = await response.json()
  if (!response.ok) {
    const detail = payload?.detail
    throw new Error(typeof detail === 'string' ? detail : '场地流程操作失败')
  }
  return payload
}

export async function listVenueChanges(): Promise<{ items: VenueChange[] }> {
  return readJson(await request('/api/venue-flow/changes'))
}

export async function createVenueChange(
  scheduleId: number,
  targetVenue: string,
  reason = '',
): Promise<{ ok: boolean; message: string; change: VenueChange }> {
  return readJson(await request(`/api/venue-flow/schedules/${scheduleId}/changes`, {
    method: 'POST',
    body: JSON.stringify({ target_venue: targetVenue, reason }),
  }))
}

export async function runVenueChangeAction(
  changeId: number,
  action: string,
  note = '',
): Promise<{ ok: boolean; message: string; change?: VenueChange }> {
  return readJson(await request(`/api/venue-flow/changes/${changeId}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, note }),
  }))
}

export async function listVenueBookings(): Promise<{ items: VenueBooking[] }> {
  return readJson(await request('/api/venue-flow/bookings'))
}

export async function submitVenueBooking(values: {
  venue: string
  date: string
  schedule_id?: string
  event?: string
  purpose?: string
}): Promise<{ ok: boolean; message: string; booking: VenueBooking }> {
  return readJson(await request('/api/venue-flow/bookings', {
    method: 'POST',
    body: JSON.stringify(values),
  }))
}

export async function confirmVenueBookings(
  bookingIds: number[],
): Promise<{ ok: boolean; message: string; results: any[] }> {
  return readJson(await request('/api/venue-flow/bookings/confirm', {
    method: 'POST',
    body: JSON.stringify({ booking_ids: bookingIds }),
  }))
}

export async function runVenueBookingAction(
  bookingId: number,
  action: string,
): Promise<{ ok: boolean; message: string; booking?: VenueBooking }> {
  return readJson(await request(`/api/venue-flow/bookings/${bookingId}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  }))
}

export async function getScheduleVenueView(scheduleId: number): Promise<any> {
  return readJson(await request(`/api/venue-flow/schedules/${scheduleId}`))
}

export async function listVenueReceipts(): Promise<{ items: any[] }> {
  return readJson(await request('/api/venue-flow/receipts'))
}
