import arDark from '../assets/logo-ar-dark.png'
import arLight from '../assets/logo-ar-light.png'
import enDark from '../assets/logo-en-dark.png'
import enLight from '../assets/logo-en-light.png'
import type { Lang } from '../i18n'

const LOGOS = {
  ar: { light: arLight, dark: arDark },
  en: { light: enLight, dark: enDark },
}

type LogoProps = { lang: Lang; theme: 'light' | 'dark'; alt: string; className?: string }

// the ILNA logo in the site's language, with ink letters on light pages and sand ones on dark pages
export function Logo({ lang, theme, alt, className }: LogoProps) {
  return <img src={LOGOS[lang][theme]} alt={alt} className={className} />
}
