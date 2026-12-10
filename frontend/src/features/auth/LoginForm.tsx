import { useState } from 'react'
import type { FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { login, unverifiedEmail } from '../../api/auth'
import { ACCOUNT_SUSPENDED, ApiError, TEST_ACCOUNT_OFF } from '../../api/client'
import { Field } from '../../components/Field'
import { ForgotPasswordForm } from './ForgotPasswordForm'
import { primaryButton } from '../../components/styles'
import { VerifyEmailForm } from './VerifyEmailForm'

// logging in with email or username and password
export function LoginForm({ onAuthenticated }: { onAuthenticated: (token: string) => void }) {
  const { t } = useTranslation()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState('')
  // set when the account still needs its emailed code
  const [verifyEmail, setVerifyEmail] = useState<string | null>(null)
  const [forgot, setForgot] = useState(false)

  // logs in; an unverified account goes on to the code step
  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    setFormError('')
    if (!identifier.trim() || !password) return

    setBusy(true)
    try {
      onAuthenticated(await login(identifier.trim(), password))
    } catch (err) {
      if (err instanceof ApiError && err.status === 403 && err.detail === ACCOUNT_SUSPENDED) setFormError(t('errors.suspended'))
      else if (err instanceof ApiError && err.status === 403 && err.detail === TEST_ACCOUNT_OFF) setFormError(t('notices.testOff'))
      else if (err instanceof ApiError && err.status === 403 && unverifiedEmail(err.detail)) setVerifyEmail(unverifiedEmail(err.detail))
      else if (err instanceof ApiError && err.status === 401) setFormError(t('errors.badLogin'))
      else if (err instanceof ApiError && err.status === 429) setFormError(t('errors.tooManyTries'))
      else if (err instanceof ApiError && err.status === 0) setFormError(t('errors.network'))
      else setFormError(t('errors.generic'))
    } finally {
      setBusy(false)
    }
  }

  if (verifyEmail) {
    return <VerifyEmailForm email={verifyEmail} onAuthenticated={onAuthenticated} onBack={() => setVerifyEmail(null)} />
  }
  if (forgot) {
    return <ForgotPasswordForm initialIdentifier={identifier.trim()} onAuthenticated={onAuthenticated} onBack={() => setForgot(false)} />
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <h2 className="font-serif text-2xl font-semibold">{t('auth.loginTitle')}</h2>

      <Field
        label={t('auth.identifier')}
        value={identifier}
        onChange={(e) => setIdentifier(e.target.value)}
        autoComplete="username"
        error={submitted && !identifier.trim() ? t('errors.required') : undefined}
      />
      <Field
        label={t('auth.password')}
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        error={submitted && !password ? t('errors.required') : undefined}
      />
      <div className="-mt-2 text-end">
        <button type="button" onClick={() => setForgot(true)} className="text-sm font-medium text-muted hover:text-fg hover:underline">
          {t('auth.forgotLink')}
        </button>
      </div>

      {formError && (
        <p role="alert" className="text-sm text-danger">
          {formError}
        </p>
      )}

      <button type="submit" disabled={busy} className={primaryButton}>
        {busy ? t('auth.working') : t('auth.submitLogin')}
      </button>
    </form>
  )
}
