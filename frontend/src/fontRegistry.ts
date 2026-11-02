import registryData from '../../shared/font_registry.json'

export type FontScript =
  | 'devanagari' | 'latin' | 'gujarati' | 'tamil' | 'telugu'
  | 'bengali' | 'gurmukhi' | 'arabic' | 'kannada' | 'malayalam'

export type FontEntry = {
  id: string
  family: string
  categories: string[]
  scripts: FontScript[]
  weights: number[]
  repository_path: string
  preview_text: string
}

const registry = registryData as {
  source: string
  source_url_template: string
  fonts: FontEntry[]
}

export const fontRegistry = registry.fonts
export const fontCategories = [
  'All Fonts', 'Hindi', 'English', 'Bold', 'Stylish', 'Handwriting',
  'Cinematic', 'Modern', 'Gaming',
]

const languageScripts: Record<string, FontScript> = {
  hi: 'devanagari',
  mr: 'devanagari',
  en: 'latin',
  auto: 'latin',
  gu: 'gujarati',
  ta: 'tamil',
  te: 'telugu',
  bn: 'bengali',
  pa: 'gurmukhi',
  ur: 'arabic',
  kn: 'kannada',
  ml: 'malayalam',
}

const fallbackFamilies: Record<FontScript, string> = {
  devanagari: 'Noto Sans Devanagari',
  latin: 'Poppins',
  gujarati: 'Noto Sans Gujarati',
  tamil: 'Noto Sans Tamil',
  telugu: 'Noto Sans Telugu',
  bengali: 'Noto Sans Bengali',
  gurmukhi: 'Noto Sans Gurmukhi',
  arabic: 'Noto Nastaliq Urdu',
  kannada: 'Noto Sans Kannada',
  malayalam: 'Noto Sans Malayalam',
}

const scriptPatterns: Array<[RegExp, FontScript]> = [
  [/[\u0900-\u097F]/, 'devanagari'],
  [/[\u0980-\u09FF]/, 'bengali'],
  [/[\u0A00-\u0A7F]/, 'gurmukhi'],
  [/[\u0A80-\u0AFF]/, 'gujarati'],
  [/[\u0B80-\u0BFF]/, 'tamil'],
  [/[\u0C00-\u0C7F]/, 'telugu'],
  [/[\u0C80-\u0CFF]/, 'kannada'],
  [/[\u0D00-\u0D7F]/, 'malayalam'],
  [/[\u0600-\u06FF]/, 'arabic'],
  [/[A-Za-z\u00C0-\u024F]/, 'latin'],
]

export function scriptForLanguage(language: string): FontScript {
  return languageScripts[language] || 'latin'
}

export function fontsForLanguage(language: string, text = ''): FontEntry[] {
  const scripts = scriptPatterns.filter(([pattern]) => pattern.test(text)).map(([, script]) => script)
  if (!scripts.length) scripts.push(scriptForLanguage(language))
  return fontRegistry.filter(font => scripts.every(script => font.scripts.includes(script)))
}

export function fallbackFontForLanguage(language: string): string {
  return fallbackFamilies[scriptForLanguage(language)]
}

export function fontForFamily(family: string): FontEntry | undefined {
  return fontRegistry.find(font => font.family === family)
}

export function fontStylesheetUrl(font: FontEntry): string {
  const url = new URL(registry.source_url_template.replace(
    '{family}',
    encodeURIComponent(font.family).replace(/%20/g, '+'),
  ))
  url.searchParams.set('family', `${font.family}:wght@${font.weights.join(';')}`)
  return url.toString()
}
