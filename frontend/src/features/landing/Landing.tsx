import { useTranslation } from 'react-i18next'

import { AuthCard } from '../auth/AuthCard'
import { Header } from '../../components/Header'
import { Intro, IntroNote } from './Intro'

const YEAR = new Date().getFullYear()

// a message shown above the sign-in card, e.g. after a password change logs the user out
export type LandingNotice = 'passwordChanged' | 'suspended' | 'testOff'

type LandingProps = { notice: LandingNotice | null; onAuthenticated: (token: string) => void }

// the page for visitors who aren't logged in: what ILNA is, and the sign-in card
export function Landing({ notice, onAuthenticated }: LandingProps) {
  const { t } = useTranslation()

  return (
    <div className="landing-glow flex min-h-screen flex-col">
      <div className="ink border-b border-line">
        <Header />
      </div>
      <main className="mx-auto grid w-full max-w-6xl flex-1 grid-cols-1 items-center gap-10 px-5 py-8 sm:px-8 lg:grid-cols-2 lg:gap-16">
        <Intro />
        <div className="mx-auto w-full max-w-md lg:max-w-none">
          {notice && (
            <p role="status" className="mb-4 rounded-xl border border-line border-s-4 border-s-accent bg-card px-4 py-3 text-sm shadow-soft">
              {t(`notices.${notice}`)}
            </p>
          )}
          <AuthCard onAuthenticated={onAuthenticated} />
          <IntroNote className="mt-6 lg:hidden" />
        </div>
      </main>
      <footer className="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-2 px-5 py-6 text-sm text-muted sm:px-8">
        <span>{t('footer', { year: YEAR })}</span>
      </footer>
    </div>
  )
}
