import type { CourseColor } from '../../api/courses'

// full class names so Tailwind finds them; blue is the brand's, the other shades read well on both the light and dark backgrounds
export const COURSE_COLOR_CLASS: Record<CourseColor, string> = {
  blue: 'bg-brand-blue',
  green: 'bg-green-600',
  purple: 'bg-purple-500',
  orange: 'bg-orange-500',
  pink: 'bg-pink-500',
  teal: 'bg-teal-500',
  red: 'bg-red-500',
  gray: 'bg-stone-500',
}

// a course without a color uses the app's accent
export function courseColorClass(color: CourseColor | null) {
  return color ? COURSE_COLOR_CLASS[color] : 'bg-accent'
}
