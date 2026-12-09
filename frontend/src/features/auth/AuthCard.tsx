import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { LoginForm } from './LoginForm'
import { RegisterForm } from './RegisterForm'

type Tab = 'login' | 'signup'

// the sign-in card on the landing page: Log in and Sign up tabs
export function AuthCard({ onAuthenticated }: { onAuthenticated: (token: string) => void }) {
  const { t } = useTranslation()
  const [tab, setTab] = useState<Tab>('login')

  // a tab's look, raised when it's the open one
  const tabClass = (active: boolean) =>
    `h-10 flex-1 rounded-full text-sm font-medium transition-colors ${active ? 'bg-primary text-primary-fg shadow-sm' : 'text-muted hover:text-fg'}`

  return (
    <div className="w-full rounded-3xl border border-line bg-card p-5 shadow-lift sm:p-8">
      <div role="tablist" className="mb-6 flex rounded-full bg-surface p-1">
        {(['login', 'signup'] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            aria-controls="auth-panel"
            onClick={() => setTab(id)}
            className={tabClass(tab === id)}
          >
            {t(`auth.${id}`)}
          </button>
        ))}
      </div>

      <div role="tabpanel" id="auth-panel" aria-labelledby={`tab-${tab}`}>
        {tab === 'login' ? (
          <LoginForm onAuthenticated={onAuthenticated} />
        ) : (
          <RegisterForm onAuthenticated={onAuthenticated} />
        )}
      </div>
    </div>
  )
}
