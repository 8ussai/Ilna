import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'

import { ADMIN_USERS_PAGE, endMaintenance, fetchAdminUsers, scheduleMaintenance } from '../../api/admin'
import type { AdminUser } from '../../api/admin'
import { ApiError } from '../../api/client'
import { controlClass, FieldMessage } from '../../components/Field'
import { MaintenanceScreen } from '../maintenance/MaintenanceScreen'
import { dangerButtonInline, primaryButtonInline, secondaryButtonInline, smallSecondaryButton } from '../../components/styles'
import { formatDateTime, formatRelative, parseServerDate } from '../../lib/dates'
import { openSiteAs } from './openSiteAs'
import type { AdminMaintenanceState } from './useAdminMaintenance'

// matches MAINTENANCE_MESSAGE_MAX in backend/config.py
const MESSAGE_MAX = 1000
const MINUTE = 60_000
const QUICK_ENDS = [
  { key: 'm30', ms: 30 * MINUTE },
  { key: 'h1', ms: 60 * MINUTE },
  { key: 'h2', ms: 120 * MINUTE },
  { key: 'd1', ms: 24 * 60 * MINUTE },
] as const

// for <input type="datetime-local">, which works in the admin's own time zone
function toLocalInput(date: Date) {
  // a number as two digits
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

// a datetime-local value as a Date, or null if it isn't one
function fromLocalInput(value: string): Date | null {
  const date = new Date(value)
  return value && !Number.isNaN(date.getTime()) ? date : null
}

// the Maintenance section: close the site for a while, or open it again
export function AdminMaintenance({ maintenance }: { maintenance: AdminMaintenanceState }) {
  const { t } = useTranslation()
  const { status, serverNow, setStatus } = maintenance
  const isOn = status?.state === 'on'
  const hasWindow = status?.state === 'on' || status?.state === 'scheduled'

  const [message, setMessage] = useState('')
  const [startNow, setStartNow] = useState(true)
  const [startAt, setStartAt] = useState('')
  const [endAt, setEndAt] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const filledFrom = useRef<string | null>(null)

  // the form starts from the saved window, once per window, so a poll doesn't wipe what's being typed
  useEffect(() => {
    if (!status) return
    const key = hasWindow ? `${status.starts_at}|${status.ends_at}|${status.message}` : 'off'
    if (filledFrom.current === key) return
    filledFrom.current = key
    if (hasWindow && status.starts_at && status.ends_at) {
      // filling the form from the server is this effect's job, and filledFrom keeps it to once per window
      // oxlint-disable-next-line react/set-state-in-effect
      setMessage(status.message ?? '')
      setStartNow(status.state === 'on')
      setStartAt(toLocalInput(parseServerDate(status.starts_at)))
      setEndAt(toLocalInput(parseServerDate(status.ends_at)))
    } else {
      setStartNow(true)
      setStartAt('')
      setEndAt('')
    }
  }, [status, hasWindow])

  const start = isOn || startNow ? new Date(serverNow()) : fromLocalInput(startAt)
  const end = fromLocalInput(endAt)
  const errors = {
    message: !message.trim() ? t('errors.required') : undefined,
    start: !isOn && !startNow && !start ? t('errors.required') : undefined,
    end: !end ? t('errors.required') : start && end.getTime() <= start.getTime() ? t('admin.maintenance.errorOrder') : undefined,
  }
  // a field's error, once the form has been submitted
  const show = (field: keyof typeof errors) => (submitted ? errors[field] : undefined)

  // schedules the maintenance window
  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    setError('')
    setNotice('')
    if (errors.message || errors.start || errors.end || !end) return

    setBusy(true)
    try {
      const next = await scheduleMaintenance(
        message.trim(),
        isOn || startNow || !start ? null : start.toISOString(),
        end.toISOString(),
      )
      filledFrom.current = null
      setStatus(next)
      setSubmitted(false)
      setNotice(next.state === 'on' ? t('admin.maintenance.closedNotice') : t('admin.maintenance.scheduledNotice'))
    } catch (err) {
      if (err instanceof ApiError && err.status === 400 && String(err.detail).includes('30 days')) setError(t('admin.maintenance.errorLong'))
      else if (err instanceof ApiError && err.status === 400) setError(t('admin.maintenance.errorOrder'))
      else setError(err instanceof ApiError && err.status === 0 ? t('errors.network') : t('errors.generic'))
    } finally {
      setBusy(false)
    }
  }

  // opens the site again now; true when it worked
  async function onEnd(): Promise<boolean> {
    setBusy(true)
    setError('')
    try {
      const wasOn = isOn
      setStatus(await endMaintenance())
      filledFrom.current = null
      setMessage('')
      setNotice(wasOn ? t('admin.maintenance.openedNotice') : t('admin.maintenance.cancelledNotice'))
      return true
    } catch (err) {
      setError(err instanceof ApiError && err.status === 0 ? t('errors.network') : t('errors.generic'))
      return false
    } finally {
      setBusy(false)
    }
  }

  // sets the end a quick amount after the start
  function quickEnd(ms: number) {
    const base = start ?? new Date(serverNow())
    setEndAt(toLocalInput(new Date(base.getTime() + ms)))
  }

  return (
    <section className="space-y-6">
      <StatusCard status={status} serverNow={serverNow} busy={busy} onEnd={onEnd} />

      {notice && (
        <p role="status" className="rounded-xl border border-line bg-card shadow-soft px-4 py-3 text-sm">
          {notice}
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={onSubmit} noValidate className="space-y-5 rounded-2xl border border-line bg-card shadow-soft p-5">
          <h2 className="font-serif text-xl font-semibold">
            {hasWindow ? t('admin.maintenance.editTitle') : t('admin.maintenance.newTitle')}
          </h2>

          <MessageField value={message} onChange={setMessage} error={show('message')} />

          <StartFields
            closedSince={isOn ? (status?.starts_at ?? '') : null}
            startNow={startNow}
            onStartNowChange={setStartNow}
            startAt={startAt}
            onStartAtChange={setStartAt}
            error={show('start')}
          />

          <EndField value={endAt} onChange={setEndAt} onQuickEnd={quickEnd} error={show('end')} />

          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}

          <button type="submit" disabled={busy} className={primaryButtonInline}>
            {busy
              ? t('auth.working')
              : hasWindow
                ? t('admin.maintenance.save')
                : startNow
                  ? t('admin.maintenance.closeNow')
                  : t('admin.maintenance.schedule')}
          </button>
        </form>

        <div className="space-y-2">
          <h2 className="font-serif text-xl font-semibold">{t('admin.maintenance.preview')}</h2>
          <div className="rounded-2xl border border-dashed border-line bg-bg px-4 py-8">
            <MaintenanceScreen
              message={message.trim() || t('admin.maintenance.messagePlaceholder')}
              endsAt={end ?? new Date(serverNow() + 60 * MINUTE)}
              serverNow={serverNow}
            />
          </div>
        </div>
      </div>

      <TestUserEntry enabled={hasWindow} />
    </section>
  )
}

// what the site is set to now: open, closing at some time, or closed until some time
function maintenanceSummary(status: NonNullable<AdminMaintenanceState['status']>, serverNow: () => number, t: TFunction, language: string) {
  if (status.state === 'scheduled' && status.starts_at && status.ends_at) {
    const startsAt = parseServerDate(status.starts_at)
    return t('admin.maintenance.stateScheduled', {
      from: formatDateTime(startsAt, language),
      to: formatDateTime(parseServerDate(status.ends_at), language),
      when: formatRelative(startsAt, language, new Date(serverNow())),
    })
  }
  if (status.state === 'on' && status.ends_at) {
    const endsAt = parseServerDate(status.ends_at)
    return t('admin.maintenance.stateOn', {
      to: formatDateTime(endsAt, language),
      when: formatRelative(endsAt, language, new Date(serverNow())),
    })
  }
  return t('admin.maintenance.stateOff')
}

// the current state, with End now (or Cancel for a scheduled window), which asks first
function StatusCard({
  status,
  serverNow,
  busy,
  onEnd,
}: {
  status: AdminMaintenanceState['status']
  serverNow: () => number
  busy: boolean
  onEnd: () => Promise<boolean>
}) {
  const { t, i18n } = useTranslation()
  const [confirming, setConfirming] = useState(false)
  const isOn = status?.state === 'on'
  const hasWindow = status?.state === 'on' || status?.state === 'scheduled'
  return (
    <div
      className={`rounded-2xl border p-4 ${isOn ? 'border-danger/50 bg-danger/5' : hasWindow ? 'border-accent/50 bg-accent/5' : 'border-line bg-card'}`}
    >
      <p className="font-medium">{status ? maintenanceSummary(status, serverNow, t, i18n.language) : t('feed.loading')}</p>
      {hasWindow && (
        <div className="mt-3">
          {confirming ? (
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm">{isOn ? t('admin.maintenance.endConfirmText') : t('admin.maintenance.cancelConfirmText')}</p>
              <button type="button" onClick={() => setConfirming(false)} className={secondaryButtonInline}>
                {t('admin.cancel')}
              </button>
              <button type="button" onClick={async () => (await onEnd()) && setConfirming(false)} disabled={busy} className={dangerButtonInline}>
                {isOn ? t('admin.maintenance.endNow') : t('admin.maintenance.cancelSchedule')}
              </button>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirming(true)} className={smallSecondaryButton}>
              {isOn ? t('admin.maintenance.endNow') : t('admin.maintenance.cancelSchedule')}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

// the message shown on the closed site
function MessageField({ value, onChange, error }: { value: string; onChange: (value: string) => void; error?: string }) {
  const { t } = useTranslation()
  const messageId = useId()
  return (
    <div>
      <label htmlFor={messageId} className="mb-1.5 block text-sm font-medium">
        {t('admin.maintenance.message')}
      </label>
      <textarea
        id={messageId}
        value={value}
        maxLength={MESSAGE_MAX}
        rows={4}
        dir="auto"
        placeholder={t('admin.maintenance.messagePlaceholder')}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${messageId}-err` : `${messageId}-hint`}
        className={`${controlClass} h-auto resize-y py-2.5 ${error ? 'border-danger' : ''}`}
      />
      <FieldMessage
        id={messageId}
        error={error}
        hint={t('settings.contact.counter', { count: value.length, max: MESSAGE_MAX })}
      />
    </div>
  )
}

// when the site closes: now or at a set time; once closed, since when
function StartFields({
  closedSince,
  startNow,
  onStartNowChange,
  startAt,
  onStartAtChange,
  error,
}: {
  // when the site closed, or null while it's still open
  closedSince: string | null
  startNow: boolean
  onStartNowChange: (startNow: boolean) => void
  startAt: string
  onStartAtChange: (value: string) => void
  error?: string
}) {
  const { t, i18n } = useTranslation()
  const startId = useId()
  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">{t('admin.maintenance.start')}</legend>
      {closedSince !== null ? (
        <p className="text-sm text-muted">
          {t('admin.maintenance.closedSince', {
            time: closedSince ? formatDateTime(parseServerDate(closedSince), i18n.language) : '',
          })}
        </p>
      ) : (
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" name="start" checked={startNow} onChange={() => onStartNowChange(true)} className="accent-accent" />
            {t('admin.maintenance.startNow')}
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="radio" name="start" checked={!startNow} onChange={() => onStartNowChange(false)} className="accent-accent" />
            {t('admin.maintenance.startLater')}
          </label>
          {!startNow && (
            <div>
              <label htmlFor={startId} className="sr-only">
                {t('admin.maintenance.startLater')}
              </label>
              <input
                id={startId}
                type="datetime-local"
                value={startAt}
                onChange={(e) => onStartAtChange(e.target.value)}
                aria-invalid={error ? true : undefined}
                className={`${controlClass} ${error ? 'border-danger' : ''}`}
              />
              <FieldMessage id={startId} error={error} />
            </div>
          )}
        </div>
      )}
    </fieldset>
  )
}

// when the site opens again, with quick choices counted from the start
function EndField({
  value,
  onChange,
  onQuickEnd,
  error,
}: {
  value: string
  onChange: (value: string) => void
  onQuickEnd: (ms: number) => void
  error?: string
}) {
  const { t } = useTranslation()
  const endId = useId()
  return (
    <div>
      <label htmlFor={endId} className="mb-1.5 block text-sm font-medium">
        {t('admin.maintenance.end')}
      </label>
      <input
        id={endId}
        type="datetime-local"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${endId}-err` : `${endId}-hint`}
        className={`${controlClass} ${error ? 'border-danger' : ''}`}
      />
      <div className="mt-2 flex flex-wrap gap-2" role="group" aria-label={t('admin.maintenance.quick')}>
        {QUICK_ENDS.map((quick) => (
          <button key={quick.key} type="button" onClick={() => onQuickEnd(quick.ms)} className={smallSecondaryButton}>
            {t(`admin.maintenance.quickEnds.${quick.key}`)}
          </button>
        ))}
      </div>
      <FieldMessage id={endId} error={error} hint={t('admin.maintenance.endHint')} />
    </div>
  )
}

// Test users can use the site while it's closed, but only when opened from here.
function TestUserEntry({ enabled }: { enabled: boolean }) {
  const { t } = useTranslation()
  const [users, setUsers] = useState<AdminUser[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchAdminUsers('', 0, { test: true })
      .then((page) => setUsers(page.items.filter((u) => u.is_active)))
      .catch(() => setUsers([]))
  }, [])

  // opens the site as a test user, past maintenance
  async function open(user: AdminUser) {
    setError('')
    try {
      await openSiteAs(user.id)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 0 ? t('errors.network') : t('errors.generic'))
    }
  }

  return (
    <div className="space-y-3 rounded-2xl border border-line bg-card shadow-soft p-5">
      <h2 className="font-serif text-xl font-semibold">{t('admin.maintenance.testTitle')}</h2>
      <p className="text-sm text-muted">{enabled ? t('admin.maintenance.testExplain') : t('admin.maintenance.testOff')}</p>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {users === null ? (
        <p className="text-sm text-muted">{t('feed.loading')}</p>
      ) : users.length === 0 ? (
        <p className="text-sm text-muted">{t('admin.maintenance.noTestUsers')}</p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {users.slice(0, ADMIN_USERS_PAGE).map((user) => (
            <li key={user.id}>
              <button type="button" disabled={!enabled} onClick={() => open(user)} className={`${smallSecondaryButton} disabled:opacity-50`}>
                {t('admin.maintenance.openAs', { username: user.username })}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
