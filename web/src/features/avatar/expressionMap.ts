export const LISA_EXPRESSIONS = [
  'neutral',
  'happy',
  'sad',
  'angry',
  'relaxed',
  'surprised',
  'thinking',
  'speaking',
] as const

export type LisaExpression = (typeof LISA_EXPRESSIONS)[number]

export const LISA_VISEMES = ['aa', 'ih', 'ou', 'ee', 'oh'] as const

export type LisaViseme = (typeof LISA_VISEMES)[number]

export const VRM_EXPRESSION_ALIASES: Record<LisaExpression, readonly string[]> = {
  neutral: ['neutral'],
  happy: ['happy', 'joy'],
  sad: ['sad', 'sorrow'],
  angry: ['angry'],
  relaxed: ['relaxed', 'fun'],
  surprised: ['surprised'],
  thinking: ['thinking'],
  speaking: ['speaking'],
}

export const FALLBACK_EXPRESSIONS: readonly LisaExpression[] = ['thinking', 'speaking']

export const VRM_VISEME_ALIASES: Record<LisaViseme, readonly string[]> = {
  aa: ['aa'],
  ih: ['ih'],
  ou: ['ou', 'uu'],
  ee: ['ee'],
  oh: ['oh', 'oo'],
}

export const VRM_BLINK_ALIASES = {
  blink: ['blink'],
  blinkLeft: ['blinkLeft', 'blinkleft'],
  blinkRight: ['blinkRight', 'blinkright'],
} as const

export function isLisaExpression(value: string): value is LisaExpression {
  return (LISA_EXPRESSIONS as readonly string[]).includes(value)
}

export function isLisaViseme(value: string): value is LisaViseme {
  return (LISA_VISEMES as readonly string[]).includes(value)
}

export function resolveVrmExpression(expression: LisaExpression): string {
  return VRM_EXPRESSION_ALIASES[expression][0] ?? expression
}

export function resolveVrmExpressionName(
  expression: LisaExpression,
  available?: readonly string[] | null,
): string | null {
  const aliases = VRM_EXPRESSION_ALIASES[expression]
  if (!available?.length) return aliases[0] ?? expression

  const normalized = new Map(available.map((name) => [name.toLowerCase(), name]))
  for (const alias of aliases) {
    const match = normalized.get(alias.toLowerCase())
    if (match) return match
  }
  if (FALLBACK_EXPRESSIONS.includes(expression)) return null
  return aliases[0] ?? expression
}

export function resolveVrmViseme(viseme: LisaViseme): string {
  return VRM_VISEME_ALIASES[viseme][0] ?? viseme
}

export function resolveVrmVisemeName(
  viseme: LisaViseme,
  available?: readonly string[] | null,
): string {
  const aliases = VRM_VISEME_ALIASES[viseme]
  if (!available?.length) return aliases[0] ?? viseme
  const normalized = new Map(available.map((name) => [name.toLowerCase(), name]))
  for (const alias of aliases) {
    const match = normalized.get(alias.toLowerCase())
    if (match) return match
  }
  return aliases[0] ?? viseme
}
