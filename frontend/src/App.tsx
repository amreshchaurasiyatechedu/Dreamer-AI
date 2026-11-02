import {
  useEffect, useRef, useState, type CSSProperties, type FormEvent,
  type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent,
} from 'react'
import {
  ArrowDownToLine, ArrowLeft, ArrowRight, AudioLines, Check, ChevronDown, ChevronRight,
  Captions, Clapperboard, Clock3, CreditCard, Copy, FileVideo2, Film, FolderOpen,
  Eye, EyeOff, LayoutDashboard, LockKeyhole, LogOut, Mail, Minus, Moon, Palette,
  Play, Plus, Redo2, Save, Search, Settings2, ShieldCheck, Sparkles, Sun, Tags,
  Trash2, Undo2, Upload, UserRound, Volume2,
  WandSparkles,
  type LucideIcon,
} from 'lucide-react'
import {
  fallbackFontForLanguage,
  fontCategories,
  fontForFamily,
  fontRegistry,
  fontStylesheetUrl,
  fontsForLanguage,
} from './fontRegistry'

type WordCaption = {word: string; start: number; end: number; estimated: boolean; speaker_id?: string}
type Mode = 'word' | 'group' | 'phrase'
type Position = 'bottom' | 'center' | 'top'
type Page = 'dashboard' | 'create' | 'studio' | 'templates' | 'projects' | 'brand' | 'plans' | 'admin'
type Toast = {kind: 'success' | 'error' | 'info'; text: string}
type AuthUser = {id: string; email: string; display_name: string; role: string}
type ProjectData = {
  id: string; title: string; status: string; language: string
  duration_seconds: number | null; created_at: string; updated_at: string
  caption_style?: CaptionStyle
}
type MediaData = {id: string; project_id: string; filename: string; content_type: string; size_bytes: number; status: string}
type UsageData = {
  plan: {key: string; name: string; price_minor: number; currency: string; interval: string; limits: Record<string, number>}
  monthly_video_minutes_used: number; ai_transcriptions_used: number; monthly_exports_used: number; storage_bytes_used: number
  limits?: Record<string, number>
}
type PlanData = {
  key: string; name: string; price_minor: number; currency: string; interval: string
  limits: Record<string, number>; purchase_available: boolean
}
type BrandKitData = {
  id: string; name: string; colors: string[]; font_family: string; has_logo: boolean
  default_style: CaptionStyle; default_animation: string; default_position: Position
}
type SavedTemplate = {id: string; name: string; style: CaptionStyle; created_at: string}
type AuthView = 'login' | 'register' | 'forgot' | 'reset'
type PaletteName = 'pure-white' | 'simple' | 'vibrant' | 'neon' | 'sunset' | 'ocean' | 'pastel' | 'candy' | 'midnight' | 'forest'
type SilenceRange = {start: number; end: number}
type SentenceRange = {start: number; end: number; text: string}
type ExportOptions = {
  aspect_ratio: '9:16' | '16:9' | '1:1' | '4:5'
  resolution: 720 | 1080 | 1440 | 2160
  frame_rate: 24 | 25 | 30 | 50 | 60
  codec: 'h264' | 'h265'
  audio_bitrate: '96k' | '128k' | '192k' | '256k' | '320k'
  video_bitrate: '2M' | '5M' | '8M' | '12M' | '20M' | '35M' | '50M'
  quality: 'draft' | 'standard' | 'high'
  burn_subtitles: boolean
  preserve_audio: boolean
}
type ExportJob = {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  progress: number
  created_at: string
  updated_at: string
  filename: string
  output_ready: boolean
  options: ExportOptions
  error?: string | null
}
type CaptionSuggestions = {
  provider: 'local' | 'openai'
  source_text: string
  sentences: string[]
  important_words: string[]
  tone: string[]
  template: string
  colors: string[]
  emojis: string[]
  short_caption: string
  title: string
  description: string
  hashtags: string[]
  meaning_preserved: boolean
}
type EditAction = {index: number; before: WordCaption; after: WordCaption}
type DragState = {index: number; initialX: number; action: 'move' | 'resize-start' | 'resize-end'; before: WordCaption}
type CaptionStyle = {
  font_family: string
  font_size: number
  font_weight: number
  text_color: string
  palette: PaletteName
  gradient_start: string
  gradient_end: string
  outline_color: string
  outline_thickness: number
  shadow: number
  glow: number
  background_box: boolean
  background_color: string
  background_opacity: number
  background_radius: number
  highlight_color: string
  word_colors: string[]
  letter_spacing: number
  word_spacing: number
  line_spacing: number
  animation: string
  animation_speed: number
  animation_intensity: number
  language: string
}
type CaptionTemplate = {
  id: string
  name: string
  description: string
  animation: string
  palette: string
  text_color: string
  highlight_color: string
  outline_color: string
  outline_thickness: number
  shadow: number
  glow: number
  font_size: number
  font_weight: number
  background_box: boolean
  background_color: string
  background_opacity: number
  gradient_start: string
  gradient_end: string
}
const initialExportOptions: ExportOptions = {
  aspect_ratio: '9:16', resolution: 720, frame_rate: 30, codec: 'h264',
  audio_bitrate: '192k', video_bitrate: '8M', quality: 'standard',
  burn_subtitles: true, preserve_audio: true,
}
type OutputFile = WritableStream<Uint8Array> & {abort(reason?: unknown): Promise<void>}
type FilePickerWindow = Window & {
  showSaveFilePicker?: (options: {suggestedName: string}) => Promise<{createWritable(): Promise<OutputFile>}>
}

const API = (() => {
  const configured = import.meta.env.VITE_API_URL
  if (!configured) return `${window.location.protocol}//${window.location.hostname}:8000`
  const endpoint = new URL(configured, window.location.origin)
  const loopbackHosts = new Set(['localhost', '127.0.0.1'])
  if (loopbackHosts.has(endpoint.hostname) && loopbackHosts.has(window.location.hostname)) {
    endpoint.hostname = window.location.hostname
  }
  return endpoint.origin
})()

async function fetchApi(path: string, init: RequestInit = {}) {
  try {
    return await fetch(`${API}${path}`, {
      ...init,
      credentials: 'include',
    })
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Cannot reach the Dreamer AI backend at ${API}. Start the FastAPI server and confirm CORS_ORIGINS includes ${window.location.origin}.`,
      )
    }
    throw error
  }
}
const languages = [
  ['auto', 'Auto detect'], ['hi', 'Hindi'], ['en', 'English'], ['mr', 'Marathi'],
  ['gu', 'Gujarati'], ['ta', 'Tamil'], ['te', 'Telugu'], ['bn', 'Bengali'],
  ['pa', 'Punjabi'], ['ur', 'Urdu'], ['kn', 'Kannada'], ['ml', 'Malayalam'],
]
const palettes: Record<PaletteName, string[]> = {
  'pure-white': ['FFFFFF'],
  simple: ['FFFFFF', 'D1D5DB', '9CA3AF', '64748B'],
  vibrant: ['FFE35B', 'FF63D8', '42E5FF', '6BFF9A', 'FFAD57', 'B793FF'],
  neon: ['55EFFF', 'FF55D6', 'AA77FF', '55FF88', 'FFF355', 'FF743D'],
  sunset: ['FF5B62', 'FF8B52', 'FFC857', 'FF5DA2', 'B15EFF', 'FF6B6B'],
  ocean: ['38D9FF', '2589FF', '41E0C1', '70F0E7', '6979FF', '53B8FF'],
  pastel: ['FBCFE8', 'DDD6FE', 'BFDBFE', 'BBF7D0', 'FEF3C7'],
  candy: ['FF5DB1', 'FF8A5B', 'FFE45E', '5BE7C4', '7B79FF'],
  midnight: ['CBD5E1', '94A3B8', '818CF8', 'A78BFA', 'E879F9'],
  forest: ['BBF7D0', '86EFAC', '4ADE80', '34D399', 'A3E635'],
}
const paletteOptions: {id: PaletteName; name: string}[] = [
  {id: 'pure-white', name: 'Pure White'},
  {id: 'simple', name: 'Simple'}, {id: 'vibrant', name: 'Vibrant'},
  {id: 'neon', name: 'Neon'}, {id: 'sunset', name: 'Sunset'},
  {id: 'ocean', name: 'Ocean'}, {id: 'pastel', name: 'Pastel'},
  {id: 'candy', name: 'Candy'}, {id: 'midnight', name: 'Midnight'},
  {id: 'forest', name: 'Forest'},
]
const templates: CaptionTemplate[] = [
  {id: 'rainbow-pop', name: 'Rainbow Pop', description: 'Colorful words with a crisp pop.', animation: 'pop-in', palette: 'vibrant', text_color: 'FFFFFF', highlight_color: 'FFE34F', outline_color: '08060B', outline_thickness: 4, shadow: 3, glow: 0, font_size: 58, font_weight: 800, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: 'FFE35B', gradient_end: '55EFFF'},
  {id: 'neon-glow', name: 'Neon Glow', description: 'Electric color and luminous edge.', animation: 'word-color-transition', palette: 'neon', text_color: 'FFFFFF', highlight_color: '55EFFF', outline_color: '24102F', outline_thickness: 4, shadow: 4, glow: 5, font_size: 58, font_weight: 800, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: '55EFFF', gradient_end: 'FF55D6'},
  {id: 'creator-bold', name: 'Creator Bold', description: 'Original, high-impact creator typography.', animation: 'elastic', palette: 'vibrant', text_color: 'FFFFFF', highlight_color: 'FFE34F', outline_color: '08060B', outline_thickness: 5, shadow: 3, glow: 0, font_size: 68, font_weight: 900, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: 'FFE35B', gradient_end: '55EFFF'},
  {id: 'cinematic-gradient', name: 'Cinematic', description: 'A subtle sunset gradient with depth.', animation: 'fade-in', palette: 'sunset', text_color: 'FFFFFF', highlight_color: 'FFE34F', outline_color: '150B28', outline_thickness: 5, shadow: 5, glow: 0, font_size: 58, font_weight: 800, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: 'FFE35B', gradient_end: '55EFFF'},
  {id: 'karaoke-rainbow', name: 'Karaoke', description: 'Follow every word as it is spoken.', animation: 'karaoke-highlight', palette: 'vibrant', text_color: 'FFFFFF', highlight_color: '55EFFF', outline_color: '140A20', outline_thickness: 3, shadow: 3, glow: 1, font_size: 58, font_weight: 800, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: 'FFE35B', gradient_end: '55EFFF'},
  {id: 'minimal-clean', name: 'Minimal Clean', description: 'Quiet, clear captions for every frame.', animation: 'fade-in', palette: 'ocean', text_color: 'FFFFFF', highlight_color: 'FFE34F', outline_color: '08060B', outline_thickness: 1, shadow: 2, glow: 0, font_size: 46, font_weight: 500, background_box: true, background_color: '101018', background_opacity: 48, gradient_start: 'FFE35B', gradient_end: '55EFFF'},
  {id: 'gaming-style', name: 'Gaming', description: 'Neon energy and a punchy bounce.', animation: 'bounce', palette: 'neon', text_color: 'FFFFFF', highlight_color: '55FF88', outline_color: '100720', outline_thickness: 5, shadow: 5, glow: 4, font_size: 62, font_weight: 900, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: '55EFFF', gradient_end: 'FF55D6'},
  {id: 'podcast', name: 'Podcast', description: 'Warm, readable words for conversation.', animation: 'fade-in', palette: 'sunset', text_color: 'FFFFFF', highlight_color: 'FFC779', outline_color: '140D09', outline_thickness: 3, shadow: 3, glow: 0, font_size: 50, font_weight: 700, background_box: true, background_color: '17110D', background_opacity: 58, gradient_start: 'FFE35B', gradient_end: 'FF8B52'},
  {id: 'motivational', name: 'Motivational', description: 'Golden gradient and confident scale.', animation: 'scale-up', palette: 'sunset', text_color: 'FFFFFF', highlight_color: 'FFE34F', outline_color: '1A1005', outline_thickness: 4, shadow: 4, glow: 0, font_size: 62, font_weight: 800, background_box: false, background_color: '101018', background_opacity: 70, gradient_start: 'FFE35B', gradient_end: 'FF824D'},
  {id: 'social-viral', name: 'Social Viral', description: 'Fast, bright motion for short-form clips.', animation: 'bounce', palette: 'neon', text_color: 'FFFFFF', highlight_color: '55EFFF', outline_color: '130B21', outline_thickness: 5, shadow: 4, glow: 3, font_size: 62, font_weight: 900, background_box: true, background_color: '160B23', background_opacity: 38, gradient_start: '55EFFF', gradient_end: 'FF55D6'},
]
const defaultStyle: CaptionStyle = {
  font_family: 'auto', font_size: 58, font_weight: 800, text_color: 'FFFFFF',
  palette: 'vibrant', gradient_start: 'FFE35B', gradient_end: '55EFFF',
  outline_color: '08060B', outline_thickness: 3, shadow: 3, glow: 0,
  background_box: false, background_color: '101018', background_opacity: 70,
  background_radius: 12, highlight_color: 'FFE34F', word_colors: palettes.vibrant,
  letter_spacing: 0, word_spacing: 4, line_spacing: 1.2, animation: 'pop-in', animation_speed: 1,
  animation_intensity: 1, language: 'auto',
}
const navItems: {id: Page; label: string; icon: LucideIcon}[] = [
  {id: 'dashboard', label: 'Overview', icon: LayoutDashboard},
  {id: 'create', label: 'New video', icon: Plus},
  {id: 'studio', label: 'Caption studio', icon: Clapperboard},
  {id: 'templates', label: 'Style library', icon: Palette},
  {id: 'projects', label: 'My projects', icon: FolderOpen},
  {id: 'brand', label: 'Brand Kit', icon: Tags},
  {id: 'plans', label: 'Plans & usage', icon: CreditCard},
  {id: 'admin', label: 'Admin', icon: ShieldCheck},
]
const animationClass: Record<string, string> = {
  'pop-in': 'motion-pop', bounce: 'motion-bounce', 'zoom-in': 'motion-zoom',
  'fade-in': 'motion-fade', elastic: 'motion-elastic', 'scale-up': 'motion-scale',
  'karaoke-highlight': 'motion-karaoke', 'word-color-transition': 'motion-color',
  'word-reveal': 'motion-reveal',
}

function withPaletteInvariant(style: CaptionStyle): CaptionStyle {
  const resolvedFamily = style.font_family === 'auto'
    ? fallbackFontForLanguage(style.language) : style.font_family
  const font = fontForFamily(resolvedFamily)
  const normalized = font ? {
    ...style,
    font_weight: font.weights.reduce((closest, candidate) =>
      Math.abs(candidate - style.font_weight) < Math.abs(closest - style.font_weight) ? candidate : closest,
      font.weights[0]),
  } : style
  if (normalized.palette !== 'pure-white') return normalized
  return {
    ...normalized,
    text_color: 'FFFFFF',
    highlight_color: 'FFFFFF',
    gradient_start: 'FFFFFF',
    gradient_end: 'FFFFFF',
    word_colors: ['FFFFFF'],
  }
}

async function chooseOutputFile(name: string) {
  const picker = (window as FilePickerWindow).showSaveFilePicker
  if (!picker) return null
  const handle = await picker.call(window, {suggestedName: name})
  return handle.createWritable()
}

async function downloadResponse(response: Response, filename: string, output: OutputFile | null) {
  if (output && response.body) {
    await response.body.pipeTo(output)
    return
  }
  if (output) await output.abort('The export response did not contain a readable body.')
  const blob = await response.blob()
  const downloadUrl = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = downloadUrl
  anchor.download = filename
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
}

const hexRgb = (hex: string) => [0, 2, 4].map(index => parseInt(hex.slice(index, index + 2), 16))
function gradientColor(start: string, end: string, progress: number) {
  const first = hexRgb(start)
  const last = hexRgb(end)
  return `#${first.map((value, index) => Math.round(value + (last[index] - value) * progress).toString(16).padStart(2, '0')).join('')}`
}

function fallbackWords(segments: {start: number; end: number; text: string}[]): WordCaption[] {
  return segments.flatMap(segment => {
    const tokens = segment.text.trim().split(/\s+/).filter(Boolean)
    if (!tokens.length) return []
    const weights = tokens.map(token => Math.max(token.length, 1))
    const total = weights.reduce((sum, value) => sum + value, 0)
    const duration = Math.max(0.01, segment.end - segment.start)
    let cursor = segment.start
    return tokens.map((word, index) => {
      const end = index === tokens.length - 1
        ? segment.end
        : cursor + duration * weights[index] / total
      const result = {word, start: cursor, end: Math.max(cursor + 0.001, end), estimated: true}
      cursor = end
      return result
    })
  })
}

function findActivePosition(words: WordCaption[], timeline: number[], time: number) {
  let low = 0
  let high = timeline.length - 1
  let candidate = -1
  while (low <= high) {
    const middle = (low + high) >>> 1
    if (words[timeline[middle]].start <= time) {
      candidate = middle
      low = middle + 1
    } else high = middle - 1
  }
  return candidate >= 0 && time < words[timeline[candidate]].end ? candidate : -1
}

function previewGroup(words: WordCaption[], timeline: number[], position: number, mode: Mode, wordsPerLine: number) {
  if (position < 0 || timeline[position] === undefined) return []
  if (mode === 'word') return [timeline[position]]
  if (mode === 'group') {
    const count = Math.min(3, wordsPerLine)
    const start = Math.floor(position / count) * count
    return timeline.slice(start, start + count)
  }
  let start = position
  let end = position
  const active = words[timeline[position]]
  const startTime = active.start
  while (start > 0 && position - start < 7
    && active.end - words[timeline[start - 1]].start <= 4
    && !/[.!?…।॥]["'’”)\]]*$/.test(words[timeline[start - 1]].word)) start -= 1
  while (end < timeline.length - 1 && end - start < 7
    && words[timeline[end + 1]].end - startTime <= 4
    && !/[.!?…।॥]["'’”)\]]*$/.test(words[timeline[end]].word)) end += 1
  return timeline.slice(start, end + 1)
}

function formatDuration(seconds: number) {
  if (!Number.isFinite(seconds) || seconds <= 0) return '—'
  const minutes = Math.floor(seconds / 60)
  const remaining = Math.floor(seconds % 60)
  return `${minutes}:${String(remaining).padStart(2, '0')}`
}

function bitrateToBitsPerSecond(value: string) {
  const match = /^(\d+(?:\.\d+)?)([kKmM])?$/.exec(value)
  if (!match) return 0
  const multiplier = match[2]?.toLowerCase() === 'm' ? 1_000_000
    : match[2]?.toLowerCase() === 'k' ? 1_000 : 1
  return Number(match[1]) * multiplier
}

function apiErrorMessage(detail: unknown, fallback: string) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map(item => {
      if (!item || typeof item !== 'object') return ''
      const error = item as {loc?: unknown[]; msg?: unknown}
      const location = Array.isArray(error.loc) ? error.loc.slice(1).join('.') : ''
      return typeof error.msg === 'string'
        ? `${location ? `${location}: ` : ''}${error.msg}`
        : ''
    }).filter(Boolean)
    if (messages.length) return messages.join('; ')
  }
  if (detail && typeof detail === 'object') {
    const message = (detail as {message?: unknown}).message
    if (typeof message === 'string') return message
  }
  return fallback
}

function visibleTimelineIndices(words: WordCaption[], timeline: number[], start: number, end: number) {
  let low = 0
  let high = timeline.length
  while (low < high) {
    const middle = (low + high) >>> 1
    if (words[timeline[middle]].start < start - 2) low = middle + 1
    else high = middle
  }
  const result = []
  for (let cursor = Math.max(0, low - 1); cursor < timeline.length; cursor += 1) {
    const index = timeline[cursor]
    if (words[index].start > end) break
    if (words[index].end >= start) result.push(index)
  }
  return result
}

function aspectValue(value: ExportOptions['aspect_ratio']) {
  return value === '9:16' ? 9 / 16 : value === '4:5' ? 4 / 5 : value === '1:1' ? 1 : 16 / 9
}

export default function App() {
  const [authUser, setAuthUser] = useState<AuthUser | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authView, setAuthView] = useState<AuthView>(
    new URLSearchParams(window.location.search).has('token') ? 'reset' : 'login',
  )
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [authMessage, setAuthMessage] = useState('')
  const [authEmail, setAuthEmail] = useState('')
  const [authPassword, setAuthPassword] = useState('')
  const [authName, setAuthName] = useState('')
  const [authTermsAccepted, setAuthTermsAccepted] = useState(false)
  const [authRememberMe, setAuthRememberMe] = useState(true)
  const [googleConfigured, setGoogleConfigured] = useState(false)
  const csrfToken = useRef('')
  const [page, setPage] = useState<Page>('dashboard')
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    localStorage.getItem('dreamer-theme') === 'light' ? 'light' : 'dark')
  const [file, setFile] = useState<File | null>(null)
  const [url, setUrl] = useState('')
  const [language, setLanguage] = useState('auto')
  const [denoise, setDenoise] = useState(false)
  const [busy, setBusy] = useState(false)
  const [toast, setToast] = useState<Toast | null>(null)
  const [captions, setCaptions] = useState<WordCaption[]>([])
  const [timeline, setTimeline] = useState<number[]>([])
  const [visibleWords, setVisibleWords] = useState(100)
  const [template, setTemplate] = useState('rainbow-pop')
  const [mode, setMode] = useState<Mode>('word')
  const [position, setPosition] = useState<Position>('bottom')
  const [wordsPerLine, setWordsPerLine] = useState(3)
  const [style, setStyle] = useState<CaptionStyle>(defaultStyle)
  const [detected, setDetected] = useState('')
  const [previewTime, setPreviewTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [aspectRatio, setAspectRatio] = useState(16 / 9)
  const [exportCount, setExportCount] = useState(0)
  const [silences, setSilences] = useState<SilenceRange[]>([])
  const [sentences, setSentences] = useState<SentenceRange[]>([])
  const [speakerDetection, setSpeakerDetection] = useState(false)
  const [speakerSupported, setSpeakerSupported] = useState(false)
  const [capabilitiesReady, setCapabilitiesReady] = useState(false)
  const [exportOptions, setExportOptions] = useState<ExportOptions>(initialExportOptions)
  const [availableCodecs, setAvailableCodecs] = useState<ExportOptions['codec'][]>([])
  const [availableResolutions, setAvailableResolutions] = useState<number[]>([])
  const [exportJobs, setExportJobs] = useState<ExportJob[]>([])
  const [exportProgress, setExportProgress] = useState(0)
  const [downloadingJobId, setDownloadingJobId] = useState('')
  const [suggestions, setSuggestions] = useState<CaptionSuggestions | null>(null)
  const [suggestionsBusy, setSuggestionsBusy] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [timelineViewportWidth, setTimelineViewportWidth] = useState(0)
  const [timelineScrollLeft, setTimelineScrollLeft] = useState(0)
  const [selectedWord, setSelectedWord] = useState(-1)
  const [undoStack, setUndoStack] = useState<EditAction[]>([])
  const [redoStack, setRedoStack] = useState<EditAction[]>([])
  const [search, setSearch] = useState('')
  const [projects, setProjects] = useState<ProjectData[]>([])
  const [currentProject, setCurrentProject] = useState<ProjectData | null>(null)
  const [cloudMediaId, setCloudMediaId] = useState('')
  const [usage, setUsage] = useState<UsageData | null>(null)
  const [plans, setPlans] = useState<PlanData[]>([])
  const [privateStorage, setPrivateStorage] = useState(false)
  const [brandKits, setBrandKits] = useState<BrandKitData[]>([])
  const [savedTemplates, setSavedTemplates] = useState<SavedTemplate[]>([])
  const [brandName, setBrandName] = useState('')
  const [brandColorsText, setBrandColorsText] = useState('')
  const [brandFont, setBrandFont] = useState('auto')
  const [templateName, setTemplateName] = useState('')
  const [workspaceBusy, setWorkspaceBusy] = useState(false)
  const [adminOverview, setAdminOverview] = useState<{
    system: {database: string; ffmpeg: string}
    totals: Record<string, number>
    failed_jobs: {id: string; status: string; error?: string}[]
  } | null>(null)
  const [adminUsers, setAdminUsers] = useState<{
    id: string; email: string; display_name: string; role: string; is_active: boolean
  }[]>([])
  const input = useRef<HTMLInputElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const timelineViewport = useRef<HTMLDivElement>(null)
  const dragState = useRef<DragState | null>(null)
  const languageForFonts = detected || language
  const captionFontText = captions.map(word => word.word).join(' ')
  const compatibleFonts = fontsForLanguage(languageForFonts, captionFontText)
  const activePosition = findActivePosition(captions, timeline, previewTime)
  const activeWordIndex = activePosition >= 0 ? timeline[activePosition] : -1
  const shownWords = previewGroup(captions, timeline, activePosition, mode, wordsPerLine)
  const selectedTemplate = templates.find(item => item.id === template) || templates[0]
  const pixelsPerSecond = Math.max(18, 54 * zoom)
  const timelineLabelWidth = 148
  const timelineWidth = Math.max(timelineViewportWidth, timelineLabelWidth + duration * pixelsPerSecond)
  const visibleStartTime = Math.max(0, (timelineScrollLeft - timelineLabelWidth) / pixelsPerSecond)
  const visibleEndTime = Math.max(0, (timelineScrollLeft + timelineViewportWidth - timelineLabelWidth) / pixelsPerSecond)
  const visibleTimelineWords = visibleTimelineIndices(captions, timeline, visibleStartTime, visibleEndTime)
  const rulerStep = Math.max(1, Math.ceil(duration / 160))
  const activeJobIds = exportJobs
    .filter(job => job.status === 'queued' || job.status === 'running')
    .map(job => job.id).join(',')
  const pageTitles: Record<Page, string> = {
    dashboard: 'Overview', create: 'Create a video', studio: 'Caption studio', templates: 'Style library',
    projects: 'My projects', brand: 'Brand Kit', plans: 'Plans & usage', admin: 'Admin',
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('dreamer-theme', theme)
  }, [theme])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(null), 4200)
    return () => window.clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    let active = true
    async function restoreSession() {
      try {
        const query = new URLSearchParams(window.location.search)
        const googleResult = query.get('auth')
        if (googleResult === 'google_success') {
          setAuthMessage('Google sign-in complete. Welcome to Dreamer AI.')
        } else if (googleResult === 'google_error') {
          const messages: Record<string, string> = {
            cancelled: 'Google sign-in was cancelled.',
            invalid_state: 'Google sign-in could not be verified. Please try again.',
            verification_failed: 'Google could not verify this sign-in. Please try again.',
            email_exists: 'An account already uses this email. Sign in with your password.',
            terms_required: 'Accept the terms on the create-account screen before using Google.',
            account_mismatch: 'The Google account details changed. Please try again.',
            account_disabled: 'This account is currently disabled.',
            unavailable: 'Google sign-in is not configured on this server.',
          }
          setAuthError(messages[query.get('reason') || ''] || 'Google sign-in failed. Please try again.')
        }
        if (googleResult) {
          query.delete('auth')
          query.delete('reason')
          const suffix = query.toString()
          window.history.replaceState({}, '', `${window.location.pathname}${suffix ? `?${suffix}` : ''}`)
        }
        const csrfResponse = await fetchApi('/api/auth/csrf')
        if (!csrfResponse.ok) throw Error('Could not initialize a secure browser session.')
        const csrfData = await csrfResponse.json() as {csrf_token: string}
        csrfToken.current = csrfData.csrf_token
        const providers = await fetchApi('/api/auth/providers')
        if (providers.ok) {
          const providerData = await providers.json() as {google?: boolean}
          setGoogleConfigured(Boolean(providerData.google))
        }
        const response = await apiRequest('/api/auth/me')
        if (response.ok) setAuthUser(await response.json() as AuthUser)
        else if (response.status === 401) {
          const error = await response.json().catch(() => ({})) as {detail?: unknown}
          if (typeof error.detail === 'string' && error.detail.toLowerCase().includes('session expired')) {
            setAuthError('Your session expired. Sign in again.')
          }
        } else throw Error(`Could not restore your sign-in session (HTTP ${response.status}).`)
      } catch (error) {
        if (active) setAuthError(error instanceof Error ? error.message : 'Authentication service unavailable.')
      } finally {
        if (active) setAuthLoading(false)
      }
    }
    void restoreSession()
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (style.font_family === 'auto'
      || compatibleFonts.some(font => font.family === style.font_family)) return
    setStyle(current => withPaletteInvariant({...current, font_family: 'auto'}))
  }, [captionFontText, languageForFonts, style.font_family])

  useEffect(() => {
    if (page !== 'studio' || !timelineViewport.current) return
    const target = timelineViewport.current
    const observer = new ResizeObserver(entries => {
      setTimelineViewportWidth(entries[0]?.contentRect.width || target.clientWidth)
    })
    observer.observe(target)
    setTimelineViewportWidth(target.clientWidth)
    return () => observer.disconnect()
  }, [page, Boolean(file), Boolean(captions.length)])

  useEffect(() => {
    const abort = new AbortController()
    fetchApi('/api/capabilities', {signal: abort.signal})
      .then(async response => {
        if (!response.ok) throw Error(`Capability check failed (${response.status}).`)
        return response.json() as Promise<{
          codecs?: string[]; resolutions?: number[]; speaker_diarization?: boolean
          private_storage?: boolean
        }>
      })
      .then(data => {
        setAvailableCodecs((data.codecs || []).filter(codec => codec === 'h264' || codec === 'h265') as ExportOptions['codec'][])
        setAvailableResolutions(data.resolutions || [])
        setSpeakerSupported(Boolean(data.speaker_diarization))
        setPrivateStorage(Boolean(data.private_storage))
        setCapabilitiesReady(true)
        if (!data.speaker_diarization) setSpeakerDetection(false)
      })
      .catch(error => {
        setCapabilitiesReady(true)
        if (!abort.signal.aborted) notify(error instanceof Error ? error.message : 'Export capabilities unavailable.', 'error')
      })
    if (!authUser) return () => abort.abort()
    apiRequest('/api/export/jobs', {signal: abort.signal})
      .then(response => response.ok ? response.json() as Promise<{jobs: ExportJob[]}> : Promise.reject(Error('Export history unavailable.')))
      .then(data => setExportJobs(data.jobs || []))
      .catch(error => {
        if (!abort.signal.aborted) notify(error instanceof Error ? error.message : 'Export history unavailable.', 'error')
      })
    return () => abort.abort()
  }, [authUser?.id])

  useEffect(() => {
    if (!authUser) return
    const userRole = authUser.role
    const abort = new AbortController()
    async function loadWorkspace() {
      try {
        const paths = ['/api/projects', '/api/usage', '/api/plans', '/api/brand-kits', '/api/templates']
        const responses = await Promise.all(paths.map(path => apiRequest(path, {signal: abort.signal})))
        const failed = responses.find(response => !response.ok)
        if (failed) throw Error(`Workspace data could not be loaded (${failed.status}).`)
        const [projectRows, usageData, planRows, kitRows, templateRows] = await Promise.all(
          responses.map(response => response.json()),
        ) as [ProjectData[], UsageData, PlanData[], BrandKitData[], SavedTemplate[]]
        setProjects(projectRows)
        setUsage(usageData)
        setPlans(planRows)
        setBrandKits(kitRows)
        setSavedTemplates(templateRows)
        if (kitRows[0]) {
          setBrandName(kitRows[0].name)
          setBrandColorsText(kitRows[0].colors.join(', '))
          setBrandFont(kitRows[0].font_family)
        }
        if (userRole === 'admin') {
          const [overviewResponse, usersResponse] = await Promise.all([
            apiRequest('/api/admin/overview', {signal: abort.signal}),
            apiRequest('/api/admin/users', {signal: abort.signal}),
          ])
          if (!overviewResponse.ok || !usersResponse.ok) throw Error('Admin workspace data is unavailable.')
          setAdminOverview(await overviewResponse.json())
          setAdminUsers(await usersResponse.json())
        } else {
          setAdminOverview(null)
          setAdminUsers([])
        }
      } catch (error) {
        if (!abort.signal.aborted) notify(error instanceof Error ? error.message : 'Workspace data unavailable.', 'error')
      }
    }
    void loadWorkspace()
    return () => abort.abort()
  }, [authUser?.id])

  useEffect(() => {
    if (busy || !activeJobIds) return
    let active = true
    let inFlight = false
    let pollingFailed = false
    const pollJobs = async () => {
      if (inFlight || pollingFailed) return
      inFlight = true
      try {
        const updates = await Promise.all(activeJobIds.split(',').map(async id => {
          const response = await apiRequest(`/api/export/jobs/${id}`)
          const data = await response.json() as ExportJob & {detail?: string}
          if (!response.ok) throw Error(data.detail || `Could not read export ${id.slice(0, 8)}.`)
          return data
        }))
        if (active) setExportJobs(current => current.map(job => updates.find(update => update.id === job.id) || job))
      } catch (error) {
        pollingFailed = true
        if (active) notify(error instanceof Error ? error.message : 'Could not refresh export progress.', 'error')
      } finally {
        inFlight = false
      }
    }
    void pollJobs()
    const timer = window.setInterval(() => void pollJobs(), 1800)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [activeJobIds, busy])

  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url)
  }, [url])

  useEffect(() => {
    const viewport = timelineViewport.current
    if (!viewport) return
    const observer = new ResizeObserver(() => setTimelineViewportWidth(viewport.clientWidth))
    observer.observe(viewport)
    setTimelineViewportWidth(viewport.clientWidth)
    return () => observer.disconnect()
  }, [page, Boolean(file)])

  function notify(text: string, kind: Toast['kind'] = 'info') {
    setToast({text, kind})
  }

  function apiRequest(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers)
    if (csrfToken.current && !['GET', 'HEAD', 'OPTIONS'].includes((init.method || 'GET').toUpperCase())) {
      headers.set('X-CSRF-Token', csrfToken.current)
    }
    return fetchApi(path, {...init, headers})
  }

  async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await apiRequest(path, init)
    const data = await response.json().catch(() => ({})) as {detail?: unknown; message?: string}
    if (!response.ok) {
      const message = response.status === 401
        && typeof data.detail === 'string'
        && data.detail.toLowerCase().includes('session expired')
        ? 'Your session expired. Sign in again.'
        : apiErrorMessage(data.detail || data.message, `Request failed (${response.status}).`)
      throw Error(message)
    }
    return data as T
  }

  async function refreshProjects() {
    setProjects(await apiJson<ProjectData[]>('/api/projects'))
  }

  async function ensureCurrentProject(): Promise<ProjectData> {
    if (currentProject) return currentProject
    const title = file?.name.replace(/\.[^.]+$/, '').trim() || 'Untitled video'
    const project = await apiJson<ProjectData>('/api/projects', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({title, language}),
    })
    setCurrentProject(project)
    setProjects(current => [project, ...current])
    return project
  }

  async function uploadPrivateMedia(project: ProjectData): Promise<string> {
    if (!file) throw Error('Choose a video before uploading it.')
    const extension = file.name.split('.').pop()?.toLowerCase() || ''
    const contentTypes: Record<string, string> = {
      mp4: 'video/mp4', mov: 'video/quicktime', mkv: 'video/x-matroska',
      webm: 'video/webm', avi: 'video/x-msvideo',
    }
    const contentType = contentTypes[extension]
    if (!contentType) throw Error('Choose an MP4, MOV, MKV, WebM, or AVI file.')
    const signed = await apiJson<{
      media: MediaData
      upload: {url: string; fields: Record<string, string>}
    }>('/api/media/upload-url', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        project_id: project.id, filename: file.name, content_type: contentType, size_bytes: file.size,
      }),
    })
    const form = new FormData()
    Object.entries(signed.upload.fields).forEach(([key, value]) => form.append(key, value))
    form.append('file', file)
    const uploadResponse = await fetch(signed.upload.url, {method: 'POST', body: form})
    if (!uploadResponse.ok) throw Error(`Private media upload failed (${uploadResponse.status}). Check the storage bucket CORS policy.`)
    await apiJson<MediaData>('/api/media/complete', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({media_id: signed.media.id}),
    })
    setCloudMediaId(signed.media.id)
    return signed.media.id
  }

  async function saveProject() {
    if (!currentProject) {
      notify('This edit is not attached to a saved project yet.', 'error')
      return
    }
    setWorkspaceBusy(true)
    try {
      const [projectResponse, captionsResponse] = await Promise.all([
        apiRequest(`/api/projects/${currentProject.id}`, {
          method: 'PATCH',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            title: currentProject.title,
            language: detected || language,
            duration_seconds: duration || undefined,
            status: 'transcribed',
            caption_style: style,
          }),
        }),
        apiRequest(`/api/projects/${currentProject.id}/captions`, {
          method: 'PUT',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(captions),
        }),
      ])
      if (!projectResponse.ok || !captionsResponse.ok) {
        const failed = !projectResponse.ok ? projectResponse : captionsResponse
        throw Error(`Project changes could not be saved (${failed.status}).`)
      }
      const updatedProject = await projectResponse.json() as ProjectData
      setCurrentProject(updatedProject)
      setProjects(current => current.map(project => project.id === updatedProject.id ? updatedProject : project))
      notify('Project and caption edits saved.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Project save failed.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function loadProject(project: ProjectData) {
    setWorkspaceBusy(true)
    try {
      const [captionRows, mediaRows] = await Promise.all([
        apiJson<{id: string; start_ms: number; end_ms: number; text: string; estimated: boolean; speaker_id?: string}[]>(
          `/api/projects/${project.id}/captions`,
        ),
        apiJson<MediaData[]>(`/api/media/projects/${project.id}`),
      ])
      const words = captionRows.map(row => ({
        word: row.text, start: row.start_ms / 1000, end: row.end_ms / 1000,
        estimated: row.estimated, speaker_id: row.speaker_id,
      }))
      setCurrentProject(project)
      setCaptions(words)
      setTimeline(words.map((_, index) => index))
      setDetected(project.language === 'auto' ? '' : project.language)
      setDuration(project.duration_seconds || 0)
      setStyle(withPaletteInvariant({...defaultStyle, ...project.caption_style}))
      setCloudMediaId('')
      const source = mediaRows.find(media => media.status === 'ready')
      if (source && privateStorage) {
        const link = await apiJson<{url: string}>(`/api/media/${source.id}/download-url`)
        const response = await fetch(link.url)
        if (!response.ok) throw Error(`Could not download project source (${response.status}).`)
        const sourceFile = new File([await response.blob()], source.filename, {type: source.content_type})
        if (url) URL.revokeObjectURL(url)
        setFile(sourceFile)
        setUrl(URL.createObjectURL(sourceFile))
        setCloudMediaId(source.id)
      } else {
        setFile(null)
        setUrl('')
      }
      setPage(words.length ? 'studio' : 'projects')
      if (!source && words.length) notify('Transcript loaded. This project has no stored source video.', 'info')
      else notify(`Opened “${project.title}”.`, 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Could not open this project.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function createProject() {
    setWorkspaceBusy(true)
    try {
      const project = await apiJson<ProjectData>('/api/projects', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({title: 'Untitled video', language}),
      })
      setProjects(current => [project, ...current])
      setCurrentProject(project)
      setPage('create')
      notify('New project created.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Could not create a project.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function saveBrandKit() {
    setWorkspaceBusy(true)
    try {
      const colors = brandColorsText.split(/[,\s]+/).filter(Boolean)
      const payload = {
        name: brandName || 'My Brand',
        colors,
        font_family: brandFont,
        default_style: style,
        default_animation: style.animation,
        default_position: position,
      }
      const existing = brandKits[0]
      const kit = await apiJson<BrandKitData>(
        existing ? `/api/brand-kits/${existing.id}` : '/api/brand-kits',
        {
          method: existing ? 'PATCH' : 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(payload),
        },
      )
      setBrandKits(current => existing
        ? current.map(item => item.id === kit.id ? kit : item)
        : [kit, ...current])
      notify('Brand Kit saved.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Brand Kit save failed.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function uploadBrandLogo(kit: BrandKitData, logo: File) {
    setWorkspaceBusy(true)
    try {
      const signed = await apiJson<{upload: {url: string; fields: Record<string, string>}; storage_key: string}>(
        `/api/brand-kits/${kit.id}/logo-upload-url`,
        {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({filename: logo.name, content_type: logo.type}),
        },
      )
      const form = new FormData()
      Object.entries(signed.upload.fields).forEach(([key, value]) => form.append(key, value))
      form.append('file', logo)
      const uploaded = await fetch(signed.upload.url, {method: 'POST', body: form})
      if (!uploaded.ok) throw Error(`Logo upload failed (${uploaded.status}). Check the storage bucket CORS policy.`)
      const updated = await apiJson<BrandKitData>(`/api/brand-kits/${kit.id}/logo-complete`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({storage_key: signed.storage_key, content_type: logo.type}),
      })
      setBrandKits(current => current.map(item => item.id === kit.id ? updated : item))
      notify('Private brand logo saved.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Logo upload failed.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function saveCustomTemplate() {
    if (!templateName.trim()) {
      notify('Enter a name for this caption preset.', 'error')
      return
    }
    setWorkspaceBusy(true)
    try {
      const item = await apiJson<SavedTemplate>('/api/templates', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: templateName, style}),
      })
      setSavedTemplates(current => [item, ...current])
      setTemplateName('')
      notify('Custom caption template saved.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Could not save this template.', 'error')
    } finally {
      setWorkspaceBusy(false)
    }
  }

  async function duplicateCustomTemplate(item: SavedTemplate) {
    try {
      const duplicate = await apiJson<SavedTemplate>(`/api/templates/${item.id}/duplicate`, {method: 'POST'})
      setSavedTemplates(current => [duplicate, ...current])
      notify('Template duplicated.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Template duplication failed.', 'error')
    }
  }

  async function deleteCustomTemplate(item: SavedTemplate) {
    try {
      const response = await apiRequest(`/api/templates/${item.id}`, {method: 'DELETE'})
      if (!response.ok) throw Error(`Template could not be deleted (${response.status}).`)
      setSavedTemplates(current => current.filter(template => template.id !== item.id))
      notify('Template deleted.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Template deletion failed.', 'error')
    }
  }

  async function applyCustomTemplate(item: SavedTemplate) {
    setStyle(withPaletteInvariant(item.style))
    if (currentProject) {
      try {
        await apiJson(`/api/projects/${currentProject.id}/apply-template`, {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({template_id: item.id}),
        })
      } catch (error) {
        notify(error instanceof Error ? error.message : 'Could not apply template to the saved project.', 'error')
        return
      }
    }
    setPage(currentProject ? 'studio' : 'brand')
    notify(`Applied “${item.name}”.`, 'success')
  }

  async function checkoutPlan(plan: PlanData) {
    if (!plan.purchase_available) return
    try {
      const result = await apiJson<{checkout_url: string}>('/api/billing/checkout', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({plan_key: plan.key}),
      })
      window.location.assign(result.checkout_url)
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Checkout could not be started.', 'error')
    }
  }

  async function setUserActive(userId: string, isActive: boolean) {
    try {
      await apiJson(`/api/admin/users/${userId}/status`, {
        method: 'PATCH',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({is_active: isActive}),
      })
      setAdminUsers(current => current.map(user => user.id === userId ? {...user, is_active: isActive} : user))
      notify(isActive ? 'Account enabled.' : 'Account disabled.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Account status update failed.', 'error')
    }
  }

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAuthBusy(true)
    setAuthError('')
    setAuthMessage('')
    try {
      let endpoint = '/api/auth/login'
      let body: Record<string, string | boolean> = {
        email: authEmail, password: authPassword, remember_me: authRememberMe,
      }
      if (authView === 'register') {
        endpoint = '/api/auth/register'
        body = {
          email: authEmail,
          password: authPassword,
          display_name: authName,
          terms_accepted: authTermsAccepted,
        }
      } else if (authView === 'forgot') {
        endpoint = '/api/auth/password-reset'
        body = {email: authEmail}
      } else if (authView === 'reset') {
        endpoint = '/api/auth/password-reset/confirm'
        body = {
          token: new URLSearchParams(window.location.search).get('token') || '',
          new_password: authPassword,
        }
      }
      const response = await apiRequest(endpoint, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body),
      })
      const result = await response.json().catch(() => ({})) as AuthUser & {csrf_token?: string; detail?: unknown; message?: string}
      if (!response.ok) throw Error(apiErrorMessage(result.detail, result.message || 'Authentication request failed.'))
      if (result.csrf_token) csrfToken.current = result.csrf_token
      if (authView === 'login' || authView === 'register') {
        setAuthUser({id: result.id, email: result.email, display_name: result.display_name, role: result.role})
        setAuthPassword('')
        setAuthError('')
      } else if (authView === 'forgot') {
        setAuthMessage(result.message || 'If that account exists, password reset instructions have been sent.')
      } else {
        window.history.replaceState({}, '', window.location.pathname)
        setAuthView('login')
        setAuthMessage('Password updated. Sign in with your new password.')
        setAuthPassword('')
      }
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : 'Authentication request failed.')
    } finally {
      setAuthBusy(false)
    }
  }

  async function startGoogleSignIn() {
    if (!googleConfigured) {
      setAuthError('Google sign-in is not configured on this server.')
      return
    }
    if (authView === 'register' && !authTermsAccepted) {
      setAuthError('Accept the terms and privacy policy to continue with Google.')
      return
    }
    setAuthBusy(true)
    setAuthError('')
    try {
      const response = await apiRequest('/api/auth/google/start', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          terms_accepted: authView === 'register' && authTermsAccepted,
        }),
      })
      const result = await response.json() as {authorization_url?: string; detail?: unknown}
      if (!response.ok || !result.authorization_url) {
        throw Error(apiErrorMessage(result.detail, 'Could not start Google sign-in.'))
      }
      window.location.assign(result.authorization_url)
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : 'Could not start Google sign-in.')
      setAuthBusy(false)
    }
  }

  async function signOut() {
    try {
      const response = await apiRequest('/api/auth/logout', {method: 'POST'})
      if (!response.ok) {
        const error = await response.json().catch(() => ({})) as {detail?: unknown}
        const message = response.status === 401 ? 'Your session expired. Sign in again.'
          : apiErrorMessage(error.detail, `Could not end the session (HTTP ${response.status}).`)
        throw Error(message)
      }
      setAuthUser(null)
      csrfToken.current = ''
      setAuthView('login')
      const csrfResponse = await fetchApi('/api/auth/csrf')
      if (csrfResponse.ok) {
        const data = await csrfResponse.json() as {csrf_token: string}
        csrfToken.current = data.csrf_token
      }
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Sign out failed.', 'error')
    }
  }

  function chooseFile(nextFile?: File) {
    if (!nextFile) return
    if (!nextFile.type.startsWith('video/')) {
      notify('Choose a video file to get started.', 'error')
      return
    }
    if (url) URL.revokeObjectURL(url)
    setFile(nextFile)
    setCurrentProject(null)
    setCloudMediaId('')
    setCaptions([])
    setTimeline([])
    setVisibleWords(100)
    setDetected('')
    setSilences([])
    setSentences([])
    setSuggestions(null)
    setSelectedWord(-1)
    setUndoStack([])
    setRedoStack([])
    setDuration(0)
    setPreviewTime(0)
    setAspectRatio(aspectValue(exportOptions.aspect_ratio))
    setUrl(URL.createObjectURL(nextFile))
    notify('Video added. Generate captions when you’re ready.', 'success')
  }

  function applyTemplate(item: CaptionTemplate) {
    setTemplate(item.id)
    setStyle(current => {
      const next = {
        ...current,
      animation: item.animation,
      palette: current.palette,
      word_colors: palettes[current.palette],
      text_color: item.text_color,
      highlight_color: item.highlight_color,
      outline_color: item.outline_color,
      outline_thickness: item.outline_thickness,
      shadow: item.shadow,
      glow: item.glow,
      font_size: item.font_size,
      font_weight: item.font_weight,
      background_box: item.background_box,
      background_color: item.background_color,
      background_opacity: item.background_opacity,
      gradient_start: item.gradient_start,
      gradient_end: item.gradient_end,
      }
      return withPaletteInvariant(current.palette === 'pure-white' ? {
        ...next,
        text_color: 'FFFFFF',
        highlight_color: 'FFFFFF',
        gradient_start: 'FFFFFF',
        gradient_end: 'FFFFFF',
        word_colors: ['FFFFFF'],
      } : next)
    })
    notify(`${item.name} style applied.`, 'success')
  }

  function updateStyle<K extends keyof CaptionStyle>(key: K, value: CaptionStyle[K]) {
    setStyle(current => {
      if (current.palette === 'pure-white' && [
        'text_color', 'highlight_color', 'gradient_start', 'gradient_end', 'word_colors',
      ].includes(key)) return current
      return {...current, [key]: value}
    })
  }

  function setExportSetting<K extends keyof ExportOptions>(key: K, value: ExportOptions[K]) {
    setExportOptions(current => ({...current, [key]: value}))
    if (key === 'aspect_ratio') setAspectRatio(aspectValue(value as ExportOptions['aspect_ratio']))
  }

  async function transcribe() {
    if (!file) {
      notify('Upload a video before generating captions.', 'error')
      return
    }
    setBusy(true)
    notify('Extracting audio and transcribing…', 'info')
    const form = new FormData()
    form.append('video', file)
    form.append('language', language)
    form.append('denoise', String(denoise))
    form.append('speaker_detection', String(speakerDetection))
    try {
      const project = await ensureCurrentProject()
      let response: Response
      if (privateStorage) {
        const mediaId = cloudMediaId || await uploadPrivateMedia(project)
        response = await apiRequest(`/api/media/${mediaId}/transcribe`, {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({language, denoise, speaker_detection: speakerDetection}),
        })
      } else {
        form.append('project_id', project.id)
        response = await apiRequest('/api/transcribe', {method: 'POST', body: form})
      }
      const data = await response.json() as {
        detail?: string | {message?: string}
        words?: {word: string; start: number; end: number; estimated?: boolean; speaker_id?: string}[]
        segments?: {start: number; end: number; text: string}[]
        language?: string
        silences?: SilenceRange[]
        sentences?: SentenceRange[]
      }
      if (!response.ok) throw Error(apiErrorMessage(data.detail, 'Transcription failed.'))
      const actualWords = (data.words || []).map(word => ({
        word: word.word, start: Number(word.start), end: Number(word.end),
        estimated: Boolean(word.estimated), speaker_id: word.speaker_id,
      })).filter(word => word.word.trim() && Number.isFinite(word.start)
        && Number.isFinite(word.end) && word.start >= 0 && word.end > word.start)
      const words = actualWords.length ? actualWords : fallbackWords(data.segments || [])
      words.sort((left, right) => left.start - right.start || left.end - right.end)
      setCaptions(words)
      setTimeline(words.map((_, index) => index))
      setSilences(data.silences || [])
      setSentences(data.sentences || [])
      setVisibleWords(100)
      setUndoStack([])
      setRedoStack([])
      setSelectedWord(-1)
      setSuggestions(null)
      setDetected(data.language || '')
      setCurrentProject(current => current ? {
        ...current,
        language: data.language || language,
        duration_seconds: duration || current.duration_seconds,
        status: words.length ? 'transcribed' : 'draft',
      } : current)
      await refreshProjects()
      setStyle(current => withPaletteInvariant({
        ...current,
        language: data.language || language,
        font_family: fontsForLanguage(
          data.language || language, words.map(word => word.word).join(' '),
        ).some(font => font.family === current.font_family)
          ? current.font_family : 'auto',
      }))
      notify(words.length
        ? `${words.length} words ready${words.some(word => word.estimated) ? ' · some timings are estimated' : ''}.`
        : 'No speech detected. Check the audio and try again.',
      words.length ? 'success' : 'info')
      setPage('studio')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Transcription failed.', 'error')
    } finally {
      setBusy(false)
    }
  }

  function pushHistory(action: EditAction) {
    setUndoStack(current => [...current.slice(-99), action])
    setRedoStack([])
  }

  function replaceWord(index: number, replacement: WordCaption) {
    const updated = captions.map((caption, itemIndex) => itemIndex === index ? replacement : caption)
    setCaptions(updated)
    setTimeline(updated.map((_, itemIndex) => itemIndex)
      .sort((left, right) => updated[left].start - updated[right].start || updated[left].end - updated[right].end))
  }

  function updateWord(index: number, key: keyof WordCaption, value: string) {
    const before = captions[index]
    if (!before) return
    if (key === 'word') {
      if (!value.trim()) return
    } else if (value.trim() === '' || !Number.isFinite(Number(value))) {
      return
    }
    const updatedValue = key === 'word' ? value : Number(value)
    const after = {...before, [key]: updatedValue} as WordCaption
    if (key === 'start') after.start = Math.min(before.end - 0.02, Math.max(0, Number(updatedValue)))
    if (key === 'end') after.end = Math.max(before.start + 0.02, Math.min(duration || Infinity, Number(updatedValue)))
    replaceWord(index, after)
    pushHistory({index, before, after})
  }

  function undoEdit() {
    const action = undoStack[undoStack.length - 1]
    if (!action) return
    replaceWord(action.index, action.before)
    setUndoStack(current => current.slice(0, -1))
    setRedoStack(current => [...current.slice(-99), action])
  }

  function redoEdit() {
    const action = redoStack[redoStack.length - 1]
    if (!action) return
    replaceWord(action.index, action.after)
    setRedoStack(current => current.slice(0, -1))
    setUndoStack(current => [...current.slice(-99), action])
  }

  function beginWordDrag(index: number, action: DragState['action'], event: ReactPointerEvent<HTMLElement>) {
    event.preventDefault()
    event.stopPropagation()
    const before = captions[index]
    if (!before) return
    dragState.current = {index, initialX: event.clientX, action, before}
    event.currentTarget.setPointerCapture(event.pointerId)
    setSelectedWord(index)
    setPreviewTime(before.start)
    if (video.current) video.current.currentTime = before.start
  }

  function moveWordDrag(event: ReactPointerEvent<HTMLElement>) {
    const active = dragState.current
    if (!active) return
    const delta = (event.clientX - active.initialX) / pixelsPerSecond
    const before = active.before
    let start = before.start
    let end = before.end
    const maxTime = duration || Infinity
    if (active.action === 'move') {
      start = Math.min(maxTime - (before.end - before.start), Math.max(0, before.start + delta))
      end = Math.min(maxTime, Math.max(start + 0.02, before.end + (start - before.start)))
    } else if (active.action === 'resize-start') {
      start = Math.max(0, Math.min(before.end - 0.02, before.start + delta))
    } else {
      end = Math.min(maxTime, Math.max(before.start + 0.02, before.end + delta))
    }
    const after = {...before, start, end}
    const updated = captions.map((caption, index) => index === active.index ? after : caption)
    setCaptions(updated)
    setTimeline(updated.map((_, index) => index)
      .sort((left, right) => updated[left].start - updated[right].start || updated[left].end - updated[right].end))
  }

  function endWordDrag() {
    const active = dragState.current
    if (!active) return
    const after = captions[active.index]
    dragState.current = null
    if (after && (after.start !== active.before.start || after.end !== active.before.end)) {
      pushHistory({index: active.index, before: active.before, after})
    }
  }

  function seekFromTimeline(event: ReactMouseEvent<HTMLDivElement>) {
    if (!duration || !timelineViewport.current) return
    const bounds = timelineViewport.current.getBoundingClientRect()
    const offset = event.clientX - bounds.left + timelineViewport.current.scrollLeft - timelineLabelWidth
    const time = Math.min(duration, Math.max(0, offset / pixelsPerSecond))
    setPreviewTime(time)
    if (video.current) video.current.currentTime = time
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null
      const editing = target instanceof HTMLInputElement
        || target instanceof HTMLTextAreaElement
        || target instanceof HTMLSelectElement
        || Boolean(target?.isContentEditable)
      if (page === 'studio' && !editing && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
        event.preventDefault()
        if (event.shiftKey) redoEdit()
        else undoEdit()
        return
      }
      if (page === 'studio' && !editing && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') {
        event.preventDefault()
        redoEdit()
        return
      }
      if (page !== 'studio' || editing) return
      if (event.code === 'Space') {
        event.preventDefault()
        if (video.current?.paused) void video.current.play()
        else video.current?.pause()
      } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault()
        const direction = event.key === 'ArrowLeft' ? -1 : 1
        const time = Math.max(0, Math.min(duration, previewTime + direction))
        setPreviewTime(time)
        if (video.current) video.current.currentTime = time
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  async function generateSuggestions() {
    if (!captions.length) {
      notify('Generate a transcript before asking for caption suggestions.', 'error')
      return
    }
    setSuggestionsBusy(true)
    try {
      const response = await apiRequest('/api/ai/captions?use_ai=true', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({words: captions, language: detected || language}),
      })
      const data = await response.json() as CaptionSuggestions & {detail?: string}
      if (!response.ok) throw Error(apiErrorMessage(data.detail, 'Caption suggestions are unavailable.'))
      setSuggestions(data)
      notify(
        data.provider === 'openai'
          ? 'AI suggestions ready. Original transcript is unchanged.'
          : 'Local suggestions ready. Original transcript is unchanged.',
        'success',
      )
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Caption suggestions failed.', 'error')
    } finally {
      setSuggestionsBusy(false)
    }
  }

  async function downloadSrt() {
    try {
      const response = await apiRequest('/api/export/srt', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({words: captions}),
      })
      if (!response.ok) throw Error('SRT export failed.')
      const blob = await response.blob()
      const downloadUrl = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = downloadUrl
      anchor.download = 'dreamer-ai-captions.srt'
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000)
      notify('Word-synced SRT downloaded.', 'success')
    } catch (error) {
      notify(error instanceof Error ? error.message : 'SRT export failed.', 'error')
    }
  }

  async function downloadJob(job: ExportJob) {
    setDownloadingJobId(job.id)
    let output: OutputFile | null = null
    try {
      output = await chooseOutputFile(job.filename || 'dreamer-ai-captioned.mp4')
      const response = await apiRequest(`/api/export/jobs/${job.id}/download`)
      if (!response.ok) {
        const result = await response.json() as {detail?: unknown}
        throw Error(apiErrorMessage(result.detail, 'This rendered file is no longer available.'))
      }
      await downloadResponse(response, job.filename || 'dreamer-ai-captioned.mp4', output)
      output = null
      notify('Rendered MP4 downloaded.', 'success')
    } catch (error) {
      if (output) await output.abort(error)
      if (error instanceof DOMException && error.name === 'AbortError') return
      notify(error instanceof Error ? error.message : 'Could not download rendered video.', 'error')
    } finally {
      setDownloadingJobId('')
    }
  }

  async function renderVideo() {
    if (!file || !captions.length) {
      notify('Add a video and generate captions before exporting.', 'error')
      return
    }
    if (!availableCodecs.includes(exportOptions.codec)) {
      notify(`${exportOptions.codec.toUpperCase()} is not available in this FFmpeg environment.`, 'error')
      return
    }
    if (!usage) {
      notify('Plan limits are still loading. Try exporting again shortly.', 'info')
      return
    }
    if (exportOptions.resolution > usage.plan.limits.max_resolution) {
      notify(`Your ${usage.plan.name} plan supports up to ${usage.plan.limits.max_resolution}p exports.`, 'error')
      return
    }
    if (exportOptions.frame_rate > usage.plan.limits.max_fps) {
      notify(`Your ${usage.plan.name} plan supports up to ${usage.plan.limits.max_fps} FPS.`, 'error')
      return
    }
    if (usage.monthly_exports_used >= usage.plan.limits.monthly_exports) {
      notify(`Your ${usage.plan.name} plan has used its ${usage.plan.limits.monthly_exports} monthly exports.`, 'error')
      return
    }
    setBusy(true)
    setExportProgress(0)
    let output: OutputFile | null = null
    const form = new FormData()
    form.append('video', file)
    form.append('segments', '[]')
    form.append('words', JSON.stringify(captions))
    form.append('template', template)
    form.append('mode', mode)
    form.append('words_per_line', String(wordsPerLine))
    form.append('position', position)
    form.append('style', JSON.stringify({...style, language: detected || language}))
    form.append('export_options', JSON.stringify(exportOptions))
    try {
      output = await chooseOutputFile('dreamer-ai-captioned.mp4')
      const response = await apiRequest('/api/export/jobs', {method: 'POST', body: form})
      const firstJob = await response.json() as ExportJob & {detail?: unknown}
      if (!response.ok) throw Error(apiErrorMessage(firstJob.detail, `Could not start render (${response.status}).`))
      setExportJobs(current => [firstJob, ...current.filter(job => job.id !== firstJob.id)].slice(0, 50))
      void apiRequest('/api/usage').then(async usageResponse => {
        if (usageResponse.ok) setUsage(await usageResponse.json() as UsageData)
      })
      notify('Export queued. You can follow its render progress here.', 'info')
      let completedJob = firstJob
      while (completedJob.status === 'queued' || completedJob.status === 'running') {
        await new Promise(resolve => window.setTimeout(resolve, 900))
        const statusResponse = await apiRequest(`/api/export/jobs/${firstJob.id}`)
        const statusData = await statusResponse.json() as ExportJob & {detail?: unknown}
        if (!statusResponse.ok) throw Error(apiErrorMessage(statusData.detail, 'Could not read export progress.'))
        completedJob = statusData
        setExportProgress(statusData.progress)
        setExportJobs(current => current.map(job => job.id === statusData.id ? statusData : job))
      }
      if (completedJob.status === 'failed') {
        throw Error(completedJob.error || 'Video render failed.')
      }
      const resultResponse = await apiRequest(`/api/export/jobs/${firstJob.id}/download`)
      if (!resultResponse.ok) {
        const errorBody = await resultResponse.json() as {detail?: unknown}
        throw Error(apiErrorMessage(errorBody.detail, 'Rendered file could not be downloaded.'))
      }
      const selectedOutput = output
      output = null
      await downloadResponse(resultResponse, 'dreamer-ai-captioned.mp4', selectedOutput)
      setExportCount(count => count + 1)
      notify('Captioned MP4 is ready to watch.', 'success')
    } catch (error) {
      if (output) await output.abort(error)
      if (error instanceof DOMException && error.name === 'AbortError') {
        notify('Export cancelled.', 'info')
      } else {
        notify(error instanceof Error ? error.message : 'MP4 export failed.', 'error')
      }
    } finally {
      setBusy(false)
      setExportProgress(0)
    }
  }

  const previewFont = style.font_family === 'auto'
    ? fallbackFontForLanguage(languageForFonts) : style.font_family
  const selectedFontEntry = fontForFamily(previewFont)
  const availableFontWeights = selectedFontEntry?.weights || [400, 500, 600, 700, 800, 900]
  const selectedFontWeight = availableFontWeights.reduce((closest, candidate) =>
    Math.abs(candidate - style.font_weight) < Math.abs(closest - style.font_weight) ? candidate : closest,
    availableFontWeights[0])
  const previewStyle: CSSProperties = {
    fontFamily: `"${previewFont}", sans-serif`,
    fontSize: `clamp(16px, ${style.font_size / 10.8}cqh, 120px)`,
    fontWeight: selectedFontWeight,
    lineHeight: style.line_spacing,
    letterSpacing: `${style.letter_spacing / 10}px`,
    gap: `${Math.max(3, style.word_spacing)}px`,
    WebkitTextStroke: `${style.outline_thickness / 10.8}cqh #${style.outline_color}`,
    textShadow: `0 0.3cqh ${style.shadow / 10.8}cqh #000, 0 0 ${style.glow / 10.8}cqh #${style.highlight_color}`,
    background: style.background_box
      ? `rgba(${hexRgb(style.background_color).join(',')},${style.background_opacity / 100})`
      : 'transparent',
    borderRadius: `${style.background_radius}px`,
  }
  const maxPlanResolution = usage?.plan.limits.max_resolution ?? 0
  const maxPlanFps = usage?.plan.limits.max_fps ?? 0
  const monthlyExportLimit = usage?.plan.limits.monthly_exports ?? 0
  const monthlyExportLimitReached = Boolean(
    usage && usage.monthly_exports_used >= monthlyExportLimit,
  )
  const exportPlanLimitExceeded = exportOptions.resolution > maxPlanResolution
    || exportOptions.frame_rate > maxPlanFps
  const estimatedOutputSizeMb = duration > 0
    ? (bitrateToBitsPerSecond(exportOptions.video_bitrate)
      + (exportOptions.preserve_audio ? bitrateToBitsPerSecond(exportOptions.audio_bitrate) : 0))
      * duration / 8_000_000
    : null

  function wordColor(index: number, active: boolean) {
    if (style.palette === 'pure-white') return '#FFFFFF'
    if (template === 'creator-bold' || style.animation === 'karaoke-highlight') {
      return active ? `#${style.highlight_color}` : `#${style.text_color}`
    }
    if (template === 'cinematic-gradient' || template === 'motivational') {
      return gradientColor(style.gradient_start, style.gradient_end, index / Math.max(1, captions.length - 1))
    }
    if (template === 'minimal-clean' || template === 'podcast') {
      return active ? `#${style.highlight_color}` : `#${style.text_color}`
    }
    if (template === 'neon-glow' || template === 'rainbow-pop' || template === 'gaming-style'
      || template === 'social-viral' || active) {
      const colors = style.word_colors.length ? style.word_colors : palettes.vibrant
      return `#${colors[index % colors.length]}`
    }
    return `#${style.text_color}`
  }

  const filteredTemplates = templates.filter(item =>
    `${item.name} ${item.description}`.toLowerCase().includes(search.toLowerCase()))
  const orderedPlans = [...plans].sort((left, right) =>
    ['free', 'starter', 'pro', 'business'].indexOf(left.key)
      - ['free', 'starter', 'pro', 'business'].indexOf(right.key))

  if (authLoading) return <div className="auth-page" data-theme={theme}>
    <div className="auth-loading"><span className="brand-mark"><Sparkles size={18}/></span><span>Securing your workspace…</span></div>
  </div>

  if (!authUser) return <AuthScreen
    view={authView}
    email={authEmail}
    password={authPassword}
    displayName={authName}
    termsAccepted={authTermsAccepted}
    rememberMe={authRememberMe}
    googleConfigured={googleConfigured}
    busy={authBusy}
    error={authError}
    message={authMessage}
    theme={theme}
    onSubmit={submitAuth}
    onEmailChange={setAuthEmail}
    onPasswordChange={setAuthPassword}
    onNameChange={setAuthName}
    onTermsAcceptedChange={setAuthTermsAccepted}
    onRememberMeChange={setAuthRememberMe}
    onGoogleSignIn={startGoogleSignIn}
    onViewChange={view => {
      setAuthView(view)
      setAuthError('')
      setAuthMessage('')
      setAuthPassword('')
    }}
    onThemeToggle={() => setTheme(current => current === 'dark' ? 'light' : 'dark')}
  />

  return <div className="app-frame" data-theme={theme}>
    <aside className="sidebar">
      <button className="brand-lockup" onClick={() => setPage('dashboard')} aria-label="Dreamer AI overview">
        <span className="brand-mark"><Sparkles size={18}/></span>
        <span className="brand-name">dreamer<span>AI</span><small>CREATOR STUDIO</small></span>
      </button>
      <div className="workspace-picker">
        <span className="workspace-avatar">D</span>
        <span><b>{authUser.display_name || authUser.email.split('@')[0]}</b><small>{authUser.role === 'admin' ? 'Administrator' : 'Personal workspace'}</small></span>
        <ChevronDown size={14}/>
      </div>
      <p className="nav-caption">WORKSPACE</p>
      <nav className="side-nav" aria-label="Main navigation">
        {navItems.filter(item => item.id !== 'admin' || authUser.role === 'admin').map(item => {
          const Icon = item.icon
          return <button key={item.id} className={`nav-item ${page === item.id ? 'selected' : ''}`}
            onClick={() => setPage(item.id)}>
            <Icon size={17}/><span>{item.label}</span>
            {item.id === 'studio' && captions.length > 0 && <small className="nav-count">{captions.length}</small>}
          </button>
        })}
      </nav>
      <div className="sidebar-grow"/>
      <div className="sidebar-tip">
        <span className="tip-icon"><WandSparkles size={16}/></span>
        <b>One word at a time.</b>
        <p>Make every spoken moment easy to follow.</p>
        <button onClick={() => setPage('create')}>Start creating <ArrowRight size={13}/></button>
      </div>
      <div className="sidebar-footer">
        <span className="user-avatar">{(authUser.display_name || authUser.email)[0].toUpperCase()}</span>
        <span><b>{authUser.display_name || authUser.email}</b><small>{authUser.role === 'admin' ? 'Administrator' : `${usage?.plan.name || 'Account'} plan`}</small></span>
        <button className="icon-button signout-button" onClick={() => void signOut()} title="Sign out" aria-label="Sign out"><LogOut size={14}/></button>
      </div>
    </aside>

    <div className="main-shell">
      <header className="topbar">
        <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14}/><b>{pageTitles[page]}</b></div>
        <div className="topbar-actions">
          <div className="system-status"><i/>{!capabilitiesReady ? 'Checking media tools…'
            : availableCodecs.length ? `Render ready · ${availableCodecs.map(codec => codec.toUpperCase()).join(' / ')}`
              : 'FFmpeg renderer unavailable'}</div>
          <button className="icon-button theme-toggle" title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            onClick={() => setTheme(current => current === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? <Sun size={17}/> : <Moon size={17}/>}
          </button>
          <button className="top-create" onClick={() => setPage('create')}><Plus size={16}/> New video</button>
        </div>
      </header>

      <main className="page-content">
        {page === 'dashboard' && <section className="dashboard-page">
          <div className="welcome-row">
            <div><p className="overline">YOUR CREATIVE WORKSPACE</p><h1>Good work starts with <em>one word.</em></h1>
              <p className="welcome-copy">Turn speech into expressive, perfectly-timed captions. Your projects and usage live in one private workspace.</p></div>
            <button className="button-primary" onClick={() => setPage('create')}><Plus size={17}/> Create new video</button>
          </div>
          <div className="metrics-grid">
            <MetricCard icon={FileVideo2} label="Saved projects" value={String(projects.length)} detail="Private to your account" accent="violet"/>
            <MetricCard icon={Clock3} label="Minutes this month" value={String(usage?.monthly_video_minutes_used ?? 0)} detail={`of ${usage?.plan.limits.monthly_video_minutes ?? 0} plan minutes`} accent="blue"/>
            <MetricCard icon={FolderOpen} label="Storage used" value={`${((usage?.storage_bytes_used || 0) / 1073741824).toFixed(2)} GB`} detail={`of ${((usage?.plan.limits.storage_mb || 0) / 1024).toFixed(1)} GB included`} accent="mint"/>
            <MetricCard icon={ArrowDownToLine} label="Completed exports" value={String(exportJobs.filter(job => job.status === 'completed').length)} detail="Available in render history" accent="amber"/>
          </div>
          <div className="dashboard-grid">
            <section className="surface-card recent-card">
              <div className="section-title"><div><p className="overline">PICK UP WHERE YOU LEFT OFF</p><h2>Recent projects</h2></div>
                {file && <span className="live-pill"><i/> ACTIVE</span>}</div>
              {projects.length ? <div className="project-preview-list">
                {projects.slice(0, 4).map(project => <button className="current-session" key={project.id} onClick={() => void loadProject(project)}>
                  <div className="session-art"><Film size={25}/><span>{project.duration_seconds ? formatDuration(project.duration_seconds) : 'DRAFT'}</span></div>
                  <div className="session-info"><b>{project.title}</b><span>{project.status} · {project.language.toUpperCase()}</span><small>Updated {new Date(project.updated_at).toLocaleDateString()}</small></div>
                  <ArrowRight size={17}/>
                </button>)}
                <button className="text-button project-list-link" onClick={() => setPage('projects')}>View all projects <ArrowRight size={14}/></button>
              </div> : file ? <div className="current-session">
                <div className="session-art"><Film size={25}/><span>{formatDuration(duration)}</span></div>
                <div className="session-info"><b>{file.name}</b><span>{captions.length ? `${captions.length} words · ${selectedTemplate.name}` : 'Video selected · captions not generated yet'}</span><small>{(file.size / 1048576).toFixed(1)} MB · {privateStorage ? 'private cloud storage' : 'temporary local upload'}</small></div>
                <button className="icon-button" aria-label="Open caption studio" onClick={() => setPage(captions.length ? 'studio' : 'create')}><ArrowRight size={17}/></button>
              </div> : <div className="empty-dashboard"><div className="empty-art"><Clapperboard size={25}/></div><b>Your first video is one click away</b><span>Create a project and generate word-level captions.</span><button className="button-secondary" onClick={() => setPage('create')}><Upload size={15}/> Choose a video</button></div>}
            </section>
            <section className="surface-card quick-card">
              <div className="section-title"><div><p className="overline">YOUR NEXT STEP</p><h2>Caption workflow</h2></div><span className="quick-icon"><Sparkles size={17}/></span></div>
              <div className="workflow-list">
                <WorkflowStep number="01" title="Create a project" detail="Projects are private to your account" done={Boolean(currentProject)}/>
                <WorkflowStep number="02" title="Transcribe speech" detail="Word timestamps with language detection" done={captions.length > 0}/>
                <WorkflowStep number="03" title="Style and export" detail="Preview captions, then render MP4" done={exportCount > 0}/>
              </div>
              <button className="button-primary wide" onClick={() => setPage(file && captions.length ? 'studio' : 'create')}>
                {file && captions.length ? 'Continue in Caption Studio' : 'Start a video'} <ArrowRight size={16}/>
              </button>
            </section>
          </div>
          <section className="surface-card featured-template">
            <div><p className="overline">STYLE SPOTLIGHT</p><h2>Find your signature look</h2><p>Ten original caption styles, all adjustable and rendered into your export.</p>
              <button className="text-button" onClick={() => setPage('templates')}>Explore the style library <ArrowRight size={15}/></button></div>
            <div className="featured-words" aria-hidden="true"><span>make</span><b>it</b><i>count.</i></div>
          </section>
        </section>}

        {page === 'create' && <section className="create-page">
          <div className="page-heading"><div><p className="overline">STEP 01 · SOURCE</p><h1>Create a new video</h1><p>Choose your video, language, and transcription settings.</p></div>
            <span className="secure-note"><Check size={14}/>{privateStorage ? 'Private media storage enabled' : 'Temporary uploads · private storage not configured'}</span></div>
          <div className="create-layout">
            <section className="surface-card source-card">
              <div className="card-heading"><span className="step-number">01</span><div><h2>Choose a source video</h2><p>Upload a clip to start your caption project.</p></div></div>
              <div className={`upload-zone ${file ? 'has-file' : ''}`}
                onDragOver={event => event.preventDefault()}
                onDrop={event => {event.preventDefault(); chooseFile(event.dataTransfer.files[0])}}
                onClick={() => input.current?.click()} role="button" tabIndex={0}
                onKeyDown={event => {if (event.key === 'Enter' || event.key === ' ') input.current?.click()}}>
                <input ref={input} hidden type="file" accept="video/*" onChange={event => chooseFile(event.target.files?.[0])}/>
                {file ? <>
                  <div className="upload-icon ready-icon"><Check size={20}/></div>
                  <b>{file.name}</b><span>{(file.size / 1048576).toFixed(1)} MB · Click to replace or drop another file</span>
                  <small>{privateStorage ? 'Stored privately with this project after upload.' : 'Source stays in this browser session.'}</small>
                </> : <>
                  <div className="upload-icon"><Upload size={21}/></div>
                  <b>Drop your video here</b><span>or <em>browse files</em> from your device</span>
                  <small>MP4 · MOV · MKV · WebM · AVI · Max 500 MB</small>
                </>}
              </div>
              <div className="settings-block">
                <div className="card-heading compact"><span className="step-number">02</span><div><h2>Transcription settings</h2><p>Choose a language or let the model detect it.</p></div></div>
                <div className="form-grid">
                  <label className="field-label">SPEECH LANGUAGE<select value={language} onChange={event => {
                    setLanguage(event.target.value); setDetected('')
                    setStyle(current => withPaletteInvariant({...current, font_family: 'auto', language: event.target.value}))
                  }}>{languages.map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label>
                  <label className="denoise-option"><input type="checkbox" checked={denoise} onChange={event => setDenoise(event.target.checked)}/>
                    <span><b>Clean background noise</b><small>Apply audio denoising before transcription</small></span></label>
                </div>
                <label className={`denoise-option speaker-option ${speakerSupported ? '' : 'option-unavailable'}`}>
                  <input type="checkbox" checked={speakerDetection} disabled={!speakerSupported}
                    onChange={event => setSpeakerDetection(event.target.checked)}/>
                  <span><b>Detect speakers</b><small>{speakerSupported ? 'Opt-in hosted diarization sends audio to your configured provider.' : 'Requires a configured hosted diarization provider.'}</small></span>
                </label>
                <button className="button-primary transcribe-button" disabled={!file || busy} onClick={transcribe}>
                  {busy ? <span className="spinner"/> : <WandSparkles size={17}/>}
                  {busy ? 'Transcribing your video…' : captions.length ? 'Transcribe again' : 'Generate word captions'}
                  {!busy && <ArrowRight size={16}/>}
                </button>
                {busy && <>
                  <div className="loading-track"><span/></div>
                  <div className="transcription-skeleton" aria-label="Preparing word captions">
                    <i/><i/><i/>
                  </div>
                </>}
              </div>
            </section>
            <aside className="surface-card process-card">
              <div className="process-art"><div className="waveform"><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/></div><span><AudioLines size={17}/> WORD-LEVEL TIMING</span></div>
              <h2>Words, right on time.</h2><p>Dreamer AI aligns each recognized word to the audio, so you can edit, preview, and export with confidence.</p>
              <div className="process-points"><span><Check size={14}/> Hindi and multilingual text</span><span><Check size={14}/> Timestamp-based animation</span><span><Check size={14}/> Original audio preserved in export</span></div>
              {captions.length > 0 && <button className="button-secondary wide" onClick={() => setPage('studio')}>Open Caption Studio <ArrowRight size={15}/></button>}
            </aside>
          </div>
          {captions.length > 0 && <section className="surface-card transcript-summary">
            <div><p className="overline">TRANSCRIPTION READY</p><h2>{captions.length} words ready for styling</h2><p>{detected ? `Language detected: ${detected.toUpperCase()}` : 'You can edit word text and timestamps in Caption Studio.'}</p></div>
            <button className="button-primary" onClick={() => setPage('studio')}>Continue to studio <ArrowRight size={16}/></button>
          </section>}
        </section>}

        {page === 'templates' && <section className="templates-page">
          <div className="page-heading template-heading"><div><p className="overline">A LOOK FOR EVERY STORY</p><h1>Style library</h1><p>Explore ten original caption treatments. Choose one to customize it in the studio.</p></div>
            <label className="search-field"><Search size={16}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Find a style…"/></label></div>
          <div className="template-gallery">{filteredTemplates.map(item => <TemplateCard key={item.id} item={item}
            active={template === item.id} onSelect={() => {applyTemplate(item); setPage(file && captions.length ? 'studio' : 'templates')}}/>)}</div>
          {!filteredTemplates.length && <div className="empty-search"><Search size={24}/><b>No styles match “{search}”</b><span>Try another name or clear the search.</span></div>}
          <div className="notice-card"><Sparkles size={18}/><span><b>Original by design.</b> Creator Bold is an original high-impact treatment, not a reproduction of another creator’s brand or assets.</span></div>
        </section>}

        {page === 'projects' && <section className="workspace-page">
          <div className="page-heading"><div><p className="overline">YOUR PRIVATE WORKSPACE</p><h1>My projects</h1>
            <p>Project metadata and captions are saved to your account. Source files are retained privately when object storage is configured.</p></div>
            <button className="button-primary" disabled={workspaceBusy} onClick={() => void createProject()}><Plus size={16}/> New project</button>
          </div>
          {projects.length ? <div className="workspace-list">{projects.map(project => <article className="surface-card workspace-row" key={project.id}>
            <div className="workspace-row-icon"><Film size={19}/></div>
            <div className="workspace-row-copy"><b>{project.title}</b><span>{project.status} · {project.language.toUpperCase()} · {project.duration_seconds ? formatDuration(project.duration_seconds) : 'Duration pending'}</span>
              <small>Updated {new Date(project.updated_at).toLocaleString()}</small></div>
            <button className="button-secondary" disabled={workspaceBusy} onClick={() => void loadProject(project)}>Open project <ArrowRight size={14}/></button>
          </article>)}</div> : <div className="surface-card workspace-empty"><div className="empty-art"><FolderOpen size={23}/></div>
            <b>No projects yet</b><span>Create a project or start with a video to keep its captions in your workspace.</span>
            <button className="button-primary" disabled={workspaceBusy} onClick={() => void createProject()}><Plus size={15}/> Create project</button>
          </div>}
        </section>}

        {page === 'brand' && <section className="workspace-page">
          <div className="page-heading"><div><p className="overline">YOUR VISUAL IDENTITY</p><h1>Brand Kit & saved styles</h1>
            <p>Save brand colors, supported fonts, a private logo, and reusable caption settings.</p></div></div>
          <div className="workspace-two-column">
            <section className="surface-card workspace-form">
              <div className="section-title"><div><p className="overline">BRAND KIT</p><h2>{brandKits.length ? 'Update your kit' : 'Create your kit'}</h2></div><Tags size={18}/></div>
              <label className="field-label">KIT NAME<input value={brandName} onChange={event => setBrandName(event.target.value)} placeholder="My Brand"/></label>
              <label className="field-label">BRAND COLORS<input value={brandColorsText} onChange={event => setBrandColorsText(event.target.value)} placeholder="FFE35B, 8B5CF6, 55EFFF"/>
                <small className="panel-helper">Enter up to 12 six-digit hex colors separated by commas.</small></label>
              <label className="field-label">DEFAULT FONT<select value={brandFont} onChange={event => setBrandFont(event.target.value)}>
                {['auto', ...compatibleFonts.map(font => font.family)].map(font => <option key={font} value={font}>{font === 'auto' ? 'Script-matched fallback' : font}</option>)}
              </select></label>
              <label className="field-label">DEFAULT POSITION<select value={position} onChange={event => setPosition(event.target.value as Position)}>
                <option value="bottom">Bottom</option><option value="center">Center</option><option value="top">Top</option>
              </select></label>
              <div className="workspace-inline-actions"><button className="button-primary" disabled={workspaceBusy} onClick={() => void saveBrandKit()}><Save size={15}/> Save Brand Kit</button>
                <button className="button-secondary" onClick={() => setPage('studio')}>Use current style</button></div>
              {brandKits.map(kit => <div className="brand-kit-logo" key={kit.id}>
                <div><b>{kit.name}</b><small>{kit.has_logo ? 'Private logo saved' : 'No logo uploaded'} · {kit.colors.length} brand colors</small></div>
                <label className="button-secondary logo-upload-button"><Upload size={14}/>{kit.has_logo ? 'Replace logo' : 'Upload logo'}
                  <input hidden type="file" accept="image/png,image/jpeg,image/webp" disabled={workspaceBusy}
                    onChange={event => {const selected = event.target.files?.[0]; if (selected) void uploadBrandLogo(kit, selected); event.currentTarget.value = ''}}/>
                </label>
              </div>)}
              {!privateStorage && <p className="panel-helper">Logo uploads and retained media require S3-compatible private storage configured by the administrator.</p>}
            </section>
            <section className="surface-card workspace-form">
              <div className="section-title"><div><p className="overline">CUSTOM CAPTION STYLE</p><h2>Save a reusable template</h2></div><Palette size={18}/></div>
              <p className="panel-helper">The template stores the current caption style. Your timed transcript is never modified.</p>
              <label className="field-label">TEMPLATE NAME<input value={templateName} onChange={event => setTemplateName(event.target.value)} placeholder="My creator style"/></label>
              <button className="button-primary" disabled={workspaceBusy} onClick={() => void saveCustomTemplate()}><Save size={15}/> Save current style</button>
              <div className="saved-template-list">{savedTemplates.map(item => <article className="saved-template-row" key={item.id}>
                <div><b>{item.name}</b><small>{item.style.font_family} · {item.style.animation}</small></div>
                <button className="icon-button" title="Apply template" onClick={() => void applyCustomTemplate(item)}><Check size={14}/></button>
                <button className="icon-button" title="Duplicate template" onClick={() => void duplicateCustomTemplate(item)}><Copy size={14}/></button>
                <button className="icon-button" title="Delete template" onClick={() => void deleteCustomTemplate(item)}><Trash2 size={14}/></button>
              </article>)}
              {!savedTemplates.length && <div className="empty-search"><Tags size={19}/><span>No custom templates saved yet.</span></div>}</div>
            </section>
          </div>
        </section>}

        {page === 'plans' && <section className="workspace-page">
          <div className="page-heading"><div><p className="overline">ACCOUNT PLAN</p><h1>Plans & usage</h1>
            <p>Usage comes from server-recorded uploads, transcriptions, and plan limits.</p></div></div>
          {usage && <section className="surface-card usage-summary">
            <div><span>CURRENT PLAN</span><b>{usage.plan.name}</b></div>
            <div><span>VIDEO MINUTES</span><b>{usage.monthly_video_minutes_used} / {usage.plan.limits.monthly_video_minutes}</b></div>
            <div><span>AI TRANSCRIPTIONS</span><b>{usage.ai_transcriptions_used} / {usage.plan.limits.ai_transcriptions}</b></div>
            <div><span>MONTHLY EXPORTS</span><b>{usage.monthly_exports_used} / {usage.plan.limits.monthly_exports}</b></div>
            <div><span>STORAGE</span><b>{(usage.storage_bytes_used / 1073741824).toFixed(2)} GB / {(usage.plan.limits.storage_mb / 1024).toFixed(1)} GB</b></div>
          </section>}
          <div className="plans-grid">{orderedPlans.map(plan => <article className={`surface-card plan-card ${plan.key === usage?.plan.key ? 'plan-current' : ''}`} key={plan.key}>
            <p className="overline">{plan.key === usage?.plan.key ? 'CURRENT PLAN' : 'SUBSCRIPTION'}</p><h2>{plan.name}</h2>
            <strong>{plan.price_minor > 0 ? `${plan.currency} ${(plan.price_minor / 100).toFixed(2)}` : plan.key === 'free' ? 'Free' : 'Price not configured'}</strong>
            <span className="plan-interval">{plan.price_minor > 0 ? `per ${plan.interval}` : plan.key === 'free' ? 'No subscription required' : 'Billing is not yet configured'}</span>
            <ul><li>{plan.limits.monthly_video_minutes} video minutes / month</li><li>{plan.limits.max_upload_mb} MB max upload</li>
              <li>{(plan.limits.storage_mb / 1024).toFixed(1)} GB storage</li><li>Up to {plan.limits.max_resolution}p export</li>
              <li>Up to {plan.limits.max_fps} FPS · {plan.limits.monthly_exports} exports / month</li>
              <li>{plan.limits.templates} custom templates</li></ul>
            <button className={plan.key === usage?.plan.key ? 'button-secondary' : 'button-primary'} disabled={plan.key === usage?.plan.key || !plan.purchase_available}
              onClick={() => void checkoutPlan(plan)}>{plan.key === usage?.plan.key ? 'Current plan' : plan.purchase_available ? 'Continue to secure checkout' : 'Checkout unavailable'}</button>
          </article>)}</div>
          <p className="panel-helper billing-note">Paid checkout becomes available only after a real Razorpay plan ID and server credentials are configured. No payment is simulated.</p>
        </section>}

        {page === 'admin' && <section className="workspace-page">
          <div className="page-heading"><div><p className="overline">RESTRICTED WORKSPACE</p><h1>Admin overview</h1>
            <p>Operational data is read from the protected backend endpoints.</p></div></div>
          {authUser.role !== 'admin' ? <div className="surface-card workspace-empty"><ShieldCheck size={25}/><b>Administrator access required</b></div>
            : adminOverview ? <>
              <section className="metrics-grid admin-metrics">
                {Object.entries(adminOverview.totals).map(([label, value]) => <MetricCard key={label} icon={label === 'users' ? UserRound : FileVideo2}
                  label={label.replace(/_/g, ' ')} value={String(value)} detail="Live database total" accent="violet"/>)}
              </section>
              <section className="surface-card workspace-form">
                <div className="section-title"><div><p className="overline">SYSTEM HEALTH</p><h2>Services</h2></div></div>
                <p>Database: <b>{adminOverview.system.database}</b> · FFmpeg: <b>{adminOverview.system.ffmpeg}</b></p>
              </section>
              <section className="surface-card workspace-form">
                <div className="section-title"><div><p className="overline">ACCOUNT MANAGEMENT</p><h2>{adminUsers.length} recent accounts</h2></div></div>
                <div className="saved-template-list">{adminUsers.map(account => <article className="saved-template-row" key={account.id}>
                  <div><b>{account.display_name || account.email}</b><small>{account.email} · {account.role} · {account.is_active ? 'active' : 'disabled'}</small></div>
                  <button className="button-secondary" disabled={account.id === authUser.id} onClick={() => void setUserActive(account.id, !account.is_active)}>
                    {account.is_active ? 'Disable' : 'Enable'}
                  </button>
                </article>)}</div>
              </section>
              <section className="surface-card workspace-form">
                <div className="section-title"><div><p className="overline">FAILED RENDERS</p><h2>{adminOverview.failed_jobs.length} recent failures</h2></div></div>
                {adminOverview.failed_jobs.map(job => <p className="job-error" key={job.id}>{job.id} · {job.error || 'Render failed'}</p>)}
              </section>
            </> : <div className="surface-card workspace-empty"><span className="spinner"/><b>Loading protected admin data…</b></div>}
        </section>}

        {page === 'studio' && <section className="studio-page">
          <div className="studio-heading"><div><p className="overline">MAKE YOUR WORDS MOVE</p><h1>Caption Studio</h1><p>{file ? file.name : 'Add a video to begin styling captions.'}</p></div>
            <div className="studio-heading-actions"><button className="button-secondary" onClick={() => setPage('templates')}><Palette size={15}/> Browse styles</button>
              {currentProject && <button className="button-secondary" disabled={workspaceBusy || !captions.length} onClick={() => void saveProject()}><Save size={15}/> Save changes</button>}
              <button className="button-primary" disabled={!file || !captions.length || busy || !usage
                || exportPlanLimitExceeded || monthlyExportLimitReached}
                onClick={renderVideo}>{busy ? <span className="spinner"/> : <ArrowDownToLine size={16}/>} Export MP4</button></div>
          </div>
          {!file || !captions.length ? <section className="surface-card studio-empty">
            <div className="empty-art"><Clapperboard size={26}/></div><h2>{file ? 'Generate captions to open the studio' : 'Your editing canvas is waiting'}</h2>
            <p>{file ? 'Transcribe the source video first, then preview and style each timed word.' : 'Upload a video and generate word-level captions to continue.'}</p>
            <button className="button-primary" onClick={() => setPage('create')}>{file ? 'Generate captions' : 'Add a video'} <ArrowRight size={16}/></button>
          </section> : <>
            <div className="studio-layout">
              <aside className="surface-card media-panel">
                <div className="style-panel-heading"><div><p className="overline">PROJECT MEDIA</p><h2>Assets</h2></div><button className="media-add" onClick={() => input.current?.click()} title="Replace source video"><Plus size={15}/></button></div>
                <input ref={input} hidden type="file" accept="video/*" onChange={event => chooseFile(event.target.files?.[0])}/>
                <div className="media-asset selected-asset">
                  <span className="asset-thumbnail"><Film size={19}/><small>{formatDuration(duration)}</small></span>
                  <span><b>{file.name}</b><small>VIDEO · {(file.size / 1048576).toFixed(1)} MB</small></span>
                </div>
                <div className="media-asset">
                  <span className="asset-icon audio-asset-icon"><Volume2 size={16}/></span>
                  <span><b>Original audio</b><small>{silences.length ? `${silences.length} silent regions detected` : 'Audio track preserved'}</small></span>
                </div>
                <div className="media-divider"/>
                <div className="media-facts"><span>LANGUAGE</span><b>{detected ? detected.toUpperCase() : 'AUTO DETECTED'}</b></div>
                <div className="media-facts"><span>TRANSCRIPT</span><b>{captions.length.toLocaleString()} WORDS</b></div>
                <div className="media-facts"><span>SENTENCES</span><b>{sentences.length.toLocaleString()} DETECTED</b></div>
                <div className="media-facts"><span>CAPTION SIGNAL</span><b>{captions.some(word => word.estimated) ? 'ESTIMATED TIMINGS' : 'WORD TIMESTAMPS'}</b></div>
                {!!sentences.length && <div className="sentence-list">
                  <span className="sentence-list-label">SENTENCE BREAKS · CLICK TO SEEK</span>
                  {sentences.slice(0, 6).map((sentence, index) => <button key={`${index}-${sentence.start}`} onClick={() => {
                    setPreviewTime(sentence.start)
                    if (video.current) video.current.currentTime = sentence.start
                  }}><time>{sentence.start.toFixed(1)}s</time><span>{sentence.text}</span></button>)}
                  {sentences.length > 6 && <small>+{sentences.length - 6} more sentence groups</small>}
                </div>}
                <button className="button-secondary media-replace" onClick={() => input.current?.click()}><Upload size={14}/> Replace video</button>
                <div className="media-shortcuts"><span><kbd>Space</kbd> Play / pause</span><span><kbd>←</kbd><kbd>→</kbd> Seek 1 second</span><span><kbd>Ctrl</kbd><kbd>Z</kbd> Undo edit</span></div>
              </aside>
              <div className="studio-preview-column">
                <section className="surface-card preview-card">
                  <div className="preview-toolbar"><div><i className="live-dot"/> LIVE PREVIEW <span className="toolbar-divider">·</span>{formatDuration(previewTime)} <span className="toolbar-muted">/ {formatDuration(duration)}</span></div>
                    <button className="preview-play" onClick={() => video.current?.paused ? video.current?.play() : video.current?.pause()} aria-label="Play or pause video"><Play size={14}/></button></div>
                  <div className="preview-frame" style={{aspectRatio: aspectValue(exportOptions.aspect_ratio)}}>
                    <video ref={video} src={url} controls playsInline onLoadedMetadata={event => {
                      const element = event.currentTarget
                      setDuration(element.duration || 0)
                    }} onTimeUpdate={event => setPreviewTime(event.currentTarget.currentTime)}/>
                    <div className={`caption-safe-area safe-${position}`} style={{'--video-ratio': aspectRatio} as CSSProperties}>
                      {shownWords.length > 0 && <div className="caption-overlay" style={previewStyle}>
                        {shownWords.map(index => <span key={`${index}-${captions[index].start}`}
                          className={`${index === activeWordIndex ? `spoken ${style.palette === 'pure-white' && ['word-color-transition', 'karaoke-highlight'].includes(style.animation) ? '' : animationClass[style.animation] || ''}` : ''} ${style.palette !== 'pure-white' && (template === 'cinematic-gradient' || template === 'motivational') ? 'gradient-word' : ''}`}
                          style={{
                            color: wordColor(index, index === activeWordIndex),
                            ...(style.palette !== 'pure-white' && (template === 'cinematic-gradient' || template === 'motivational')
                              ? {backgroundImage: `linear-gradient(100deg, #${style.gradient_start}, #${style.gradient_end})`} : {}),
                            animationDuration: `${Math.max(60, 180 / style.animation_speed)}ms`,
                            animationIterationCount: 1,
                            '--motion-intensity': style.animation_intensity,
                          } as CSSProperties}>{captions[index].word}</span>)}
                      </div>}
                    </div>
                  </div>
                  <div className="preview-caption"><span><b>{captions.length.toLocaleString()}</b> timed words</span><span>{selectedTemplate.name}</span><span>{mode === 'word' ? 'Word-by-word' : mode === 'group' ? 'Grouped words' : 'Phrase captions'}</span></div>
                </section>
                <section className="surface-card transcript-card">
                  <div className="section-title"><div><p className="overline">TRANSCRIPT TIMELINE</p><h2>Word captions <small>{captions.length}</small></h2></div>
                    <button className="text-button compact-link" onClick={downloadSrt}><ArrowDownToLine size={14}/> Export SRT</button></div>
                  <div className="transcript-list">{captions.slice(0, visibleWords).map((caption, index) => <div className={`transcript-row ${index === activeWordIndex ? 'word-active' : ''}`} key={`${index}-${caption.start}`}>
                    <span className="word-time">{caption.start.toFixed(2)}s</span>
                    <input aria-label={`Caption word ${index + 1}`} value={caption.word} onFocus={() => setSelectedWord(index)} onChange={event => updateWord(index, 'word', event.target.value)}/>
                    <input aria-label={`Word ${index + 1} start time`} type="number" min="0" step=".01" value={caption.start} onChange={event => updateWord(index, 'start', event.target.value)}/>
                    <input aria-label={`Word ${index + 1} end time`} type="number" min="0" step=".01" value={caption.end} onChange={event => updateWord(index, 'end', event.target.value)}/>
                    {caption.speaker_id && <span className="speaker-tag">{caption.speaker_id}</span>}
                    {caption.estimated && <span className="estimated-tag">EST.</span>}
                  </div>)}</div>
                  {captions.length > visibleWords && <button className="load-more" onClick={() => setVisibleWords(value => value + 100)}>Load next 100 words <ChevronDown size={14}/></button>}
                  {captions.some(word => word.estimated) && <p className="estimated-note"><Clock3 size={13}/> Estimated timings are proportionally split from segment boundaries.</p>}
                </section>
              </div>

              <aside className="surface-card style-panel">
                <div className="style-panel-heading"><div><p className="overline">CAPTION DESIGNER</p><h2>Make it yours</h2></div><button className="text-button" onClick={() => {setStyle(defaultStyle); setTemplate('rainbow-pop'); setMode('word'); setPosition('bottom'); setWordsPerLine(3); notify('Default caption style restored.', 'success')}}>Reset</button></div>
                <div className="selected-style"><span className={`mini-swatch swatch-${selectedTemplate.id}`}><b>Aa</b></span><span><b>{selectedTemplate.name}</b><small>{selectedTemplate.description}</small></span><ChevronDown size={15}/></div>
                <button className="text-button change-style" onClick={() => setPage('templates')}>Change template <ArrowRight size={14}/></button>
                <div className="control-section">
                  <p className="control-heading">LAYOUT</p>
                  <div className="field-row">
                    <label className="field-label">CAPTION MODE<select value={mode} onChange={event => setMode(event.target.value as Mode)}>
                      <option value="word">Word by word</option><option value="group">2–3 word groups</option><option value="phrase">Phrase based</option>
                    </select></label>
                    <label className="field-label">POSITION<select value={position} onChange={event => setPosition(event.target.value as Position)}>
                      <option value="bottom">Bottom</option><option value="center">Center</option><option value="top">Top</option>
                    </select></label>
                  </div>
                  <label className="field-label full-field">WORDS PER LINE <output>{wordsPerLine}</output><input type="range" min="1" max="8" value={wordsPerLine} onChange={event => setWordsPerLine(Number(event.target.value))}/></label>
                </div>
                <div className="control-section">
                  <p className="control-heading">TYPOGRAPHY</p>
                  <FontPicker
                    fonts={compatibleFonts}
                    value={style.font_family}
                    weight={selectedFontWeight}
                    fallbackFamily={previewFont}
                    language={languageForFonts}
                    onChange={(family, weight) => {
                      setStyle(current => withPaletteInvariant({...current, font_family: family, font_weight: weight}))
                    }}
                  />
                  <div className="field-row">
                    <label className="field-label">WEIGHT<select value={selectedFontWeight}
                      onChange={event => updateStyle('font_weight', Number(event.target.value))}>
                      {availableFontWeights.map(weight => <option key={weight} value={weight}>{weight >= 800 ? 'Extra bold' : weight >= 600 ? 'Bold' : weight === 500 ? 'Medium' : weight === 400 ? 'Regular' : String(weight)}</option>)}
                    </select></label>
                    <RangeField label="SIZE" value={style.font_size} min={24} max={120} suffix="px" onChange={value => updateStyle('font_size', value)}/>
                  </div>
                  <div className="color-control-row">
                    <ColorField label="TEXT" value={style.text_color} disabled={style.palette === 'pure-white'} onChange={value => updateStyle('text_color', value)}/>
                    <ColorField label="HIGHLIGHT" value={style.highlight_color} disabled={style.palette === 'pure-white'} onChange={value => updateStyle('highlight_color', value)}/>
                    <ColorField label="OUTLINE" value={style.outline_color} onChange={value => updateStyle('outline_color', value)}/>
                  </div>
                </div>
                <div className="control-section">
                  <p className="control-heading">COLOR STORY</p>
                  <PalettePicker value={style.palette} onChange={palette => {
                    setStyle(current => ({
                      ...current,
                      palette,
                      word_colors: [...palettes[palette]],
                      ...(palette === 'pure-white' ? {
                        text_color: 'FFFFFF',
                        highlight_color: 'FFFFFF',
                        gradient_start: 'FFFFFF',
                        gradient_end: 'FFFFFF',
                      } : {}),
                    }))
                  }}/>
                  <div className="selected-palette-swatches" aria-label={`${style.palette} palette colors`}>
                    {palettes[style.palette].map((color, index) => <span key={`${color}-${index}`} style={{backgroundColor: `#${color}`}} title={`#${color}`}/>)}
                    <small>{paletteOptions.find(option => option.id === style.palette)?.name} · {palettes[style.palette].length} colors</small>
                  </div>
                  <div className="word-color-editor"><span>INDIVIDUAL WORD COLORS</span><div>{style.word_colors.map((color, index) => <input key={index} aria-label={`Word color ${index + 1}`} type="color" disabled={style.palette === 'pure-white'} value={`#${color}`} onChange={event => {
                    const colors = [...style.word_colors]
                    colors[index] = event.target.value.slice(1).toUpperCase()
                    updateStyle('word_colors', colors)
                  }}/>)}</div></div>
                  <div className="color-control-row">
                    <ColorField label="GRADIENT START" value={style.gradient_start} disabled={style.palette === 'pure-white'} onChange={value => updateStyle('gradient_start', value)}/>
                    <ColorField label="GRADIENT END" value={style.gradient_end} disabled={style.palette === 'pure-white'} onChange={value => updateStyle('gradient_end', value)}/>
                  </div>
                  {style.palette === 'pure-white' && <small className="pure-white-note">Pure White locks all caption text, highlight, word and gradient colors to #FFFFFF. Outline, shadow and motion remain customizable.</small>}
                </div>
                <div className="control-section">
                  <p className="control-heading">DEPTH & SPACING</p>
                  <div className="field-row">
                    <RangeField label="OUTLINE" value={style.outline_thickness} min={0} max={12} suffix="px" onChange={value => updateStyle('outline_thickness', value)}/>
                    <RangeField label="SHADOW" value={style.shadow} min={0} max={12} suffix="px" onChange={value => updateStyle('shadow', value)}/>
                  </div>
                  <div className="field-row">
                    <RangeField label="GLOW" value={style.glow} min={0} max={12} suffix="px" onChange={value => updateStyle('glow', value)}/>
                    <RangeField label="WORD GAP" value={style.word_spacing} min={0} max={32} suffix="px" onChange={value => updateStyle('word_spacing', value)}/>
                  </div>
                  <div className="field-row">
                    <RangeField label="LINE HEIGHT · PREVIEW" value={style.line_spacing} min={0.8} max={2} step={0.05} suffix="×" onChange={value => updateStyle('line_spacing', value)}/>
                    <RangeField label="LETTER GAP" value={style.letter_spacing} min={-5} max={20} suffix="px" onChange={value => updateStyle('letter_spacing', value)}/>
                  </div>
                  <label className="toggle-row"><input type="checkbox" checked={style.background_box} onChange={event => updateStyle('background_box', event.target.checked)}/><span><b>Caption background</b><small>Improve readability on busy footage</small></span></label>
                  {style.background_box && <div className="field-row">
                    <ColorField label="BOX COLOR" value={style.background_color} onChange={value => updateStyle('background_color', value)}/>
                    <RangeField label="OPACITY" value={style.background_opacity} min={0} max={100} suffix="%" onChange={value => updateStyle('background_opacity', value)}/>
                    <RangeField label="ROUNDING · PREVIEW" value={style.background_radius} min={0} max={32} suffix="px" onChange={value => updateStyle('background_radius', value)}/>
                  </div>}
                </div>
                <div className="control-section">
                  <p className="control-heading">MOTION</p>
                  <label className="field-label">ANIMATION<select value={style.animation} onChange={event => updateStyle('animation', event.target.value)}>
                    <option value="pop-in">Pop-in</option><option value="bounce">Bounce</option><option value="zoom-in">Zoom</option>
                    <option value="fade-in">Fade</option><option value="elastic">Elastic</option><option value="scale-up">Scale-up</option>
                    <option value="karaoke-highlight">Karaoke highlighting</option><option value="word-color-transition">Color transition</option><option value="word-reveal">Word reveal</option>
                  </select></label>
                  <div className="field-row">
                    <RangeField label="SPEED" value={style.animation_speed} min={0.25} max={3} step={0.05} suffix="×" onChange={value => updateStyle('animation_speed', value)}/>
                    <RangeField label="INTENSITY" value={style.animation_intensity} min={0.25} max={2.5} step={0.05} suffix="×" onChange={value => updateStyle('animation_intensity', value)}/>
                  </div>
                </div>
                <div className="control-section intelligence-panel">
                  <div className="control-heading-row"><p className="control-heading">AI CAPTION INTELLIGENCE</p><Sparkles size={14}/></div>
                  <p className="panel-helper">Optional suggestions for this transcript. They never alter your timed source words.</p>
                  <button className="button-secondary full-button" disabled={suggestionsBusy} onClick={generateSuggestions}>
                    {suggestionsBusy ? <span className="spinner"/> : <Sparkles size={14}/>}
                    {suggestionsBusy ? 'Analyzing transcript…' : 'Suggest captions & style'}
                  </button>
                  {suggestions && <div className="suggestion-results">
                    <span className={`provider-badge provider-${suggestions.provider}`}>{suggestions.provider === 'openai' ? 'OPTIONAL AI' : 'ON-DEVICE HEURISTICS'}</span>
                    <div className="suggestion-meta"><b>{suggestions.tone.join(' · ')}</b><button className="text-button" onClick={() => {
                      const suggested = templates.find(item => item.id === suggestions.template)
                      if (suggested) applyTemplate(suggested)
                      setStyle(current => ({...current, word_colors: suggestions.colors.map(color => color.toUpperCase())}))
                    }}>Apply suggested style</button></div>
                    <label className="field-label">SHORT CAPTION<input value={suggestions.short_caption} onChange={event => setSuggestions({...suggestions, short_caption: event.target.value})}/></label>
                    <label className="field-label">TITLE<input value={suggestions.title} onChange={event => setSuggestions({...suggestions, title: event.target.value})}/></label>
                    <label className="field-label">DESCRIPTION<textarea rows={3} value={suggestions.description} onChange={event => setSuggestions({...suggestions, description: event.target.value})}/></label>
                    <label className="field-label">HASHTAGS<input value={suggestions.hashtags.join(' ')} onChange={event => setSuggestions({...suggestions, hashtags: event.target.value.split(/\s+/).filter(Boolean)})}/></label>
                    {!!suggestions.emojis.length && <span className="suggestion-emojis">Suggested emojis: {suggestions.emojis.join(' ')}</span>}
                    {!!suggestions.important_words.length && <span className="important-words">Impact words: {suggestions.important_words.join(' · ')}</span>}
                    {suggestions.provider === 'openai' && <small className="privacy-note">Transcript was sent to your configured OpenAI provider for this opt-in request.</small>}
                  </div>}
                </div>
                <div className="control-section export-settings">
                  <div className="control-heading-row"><p className="control-heading">EXPORT SETTINGS</p><Settings2 size={14}/></div>
                  <div className="field-row">
                    <label className="field-label">ASPECT RATIO<select value={exportOptions.aspect_ratio} onChange={event => setExportSetting('aspect_ratio', event.target.value as ExportOptions['aspect_ratio'])}>
                      <option value="9:16">9:16 · Vertical</option><option value="16:9">16:9 · Landscape</option><option value="1:1">1:1 · Square</option><option value="4:5">4:5 · Portrait</option>
                    </select></label>
                    <label className="field-label">RESOLUTION<select value={exportOptions.resolution} onChange={event => setExportSetting('resolution', Number(event.target.value) as ExportOptions['resolution'])}>
                      {availableResolutions.map(resolution => <option key={resolution} value={resolution} disabled={resolution > maxPlanResolution}>
                        {resolution}p{resolution > maxPlanResolution ? ' · plan limit' : ''}
                      </option>)}
                    </select></label>
                  </div>
                  <div className="field-row">
                    <label className="field-label">FRAME RATE<select value={exportOptions.frame_rate} onChange={event => setExportSetting('frame_rate', Number(event.target.value) as ExportOptions['frame_rate'])}>
                      {[24, 25, 30, 50, 60].map(frameRate => <option key={frameRate} value={frameRate} disabled={frameRate > maxPlanFps}>
                        {frameRate} FPS{frameRate > maxPlanFps ? ' · plan limit' : ''}
                      </option>)}
                    </select></label>
                    <label className="field-label">VIDEO CODEC<select value={exportOptions.codec} onChange={event => setExportSetting('codec', event.target.value as ExportOptions['codec'])}>
                      {availableCodecs.map(codec => <option key={codec} value={codec}>{codec.toUpperCase()}</option>)}
                    </select></label>
                  </div>
                  <label className="field-label">VIDEO BITRATE<select value={exportOptions.video_bitrate} onChange={event => setExportSetting('video_bitrate', event.target.value as ExportOptions['video_bitrate'])}>
                    {['2M', '5M', '8M', '12M', '20M', '35M', '50M'].map(bitrate => <option key={bitrate}>{bitrate}</option>)}
                  </select></label>
                  <div className="field-row">
                    <label className="field-label">AUDIO BITRATE<select value={exportOptions.audio_bitrate} onChange={event => setExportSetting('audio_bitrate', event.target.value as ExportOptions['audio_bitrate'])}>
                      {['96k', '128k', '192k', '256k', '320k'].map(bitrate => <option key={bitrate}>{bitrate}</option>)}
                    </select></label>
                    <label className="field-label">QUALITY<select value={exportOptions.quality} onChange={event => setExportSetting('quality', event.target.value as ExportOptions['quality'])}>
                      {['draft', 'standard', 'high'].map(quality => <option key={quality} value={quality}>{quality[0].toUpperCase() + quality.slice(1)}</option>)}
                    </select></label>
                  </div>
                  <label className="toggle-row"><input type="checkbox" checked={exportOptions.burn_subtitles} onChange={event => setExportSetting('burn_subtitles', event.target.checked)}/><span><b>Burn captions into video</b><small>Embedded captions cannot be toggled off in playback</small></span></label>
                  <label className="toggle-row"><input type="checkbox" checked={exportOptions.preserve_audio} onChange={event => setExportSetting('preserve_audio', event.target.checked)}/><span><b>Preserve original audio</b><small>Keep the source video soundtrack</small></span></label>
                  {usage && <div className="export-plan-limits" role="status">
                    <b>{usage.plan.name} plan</b>
                    <span>Up to {usage.plan.limits.max_resolution}p · {usage.plan.limits.max_fps} FPS · {usage.monthly_exports_used}/{usage.plan.limits.monthly_exports} exports this month</span>
                    <span>Current selection: {exportOptions.resolution}p · {exportOptions.frame_rate} FPS · {exportOptions.quality}</span>
                    <span>{estimatedOutputSizeMb === null
                      ? 'Output size estimate appears after video duration is available.'
                      : `Estimated size: ${estimatedOutputSizeMb >= 1024
                        ? `${(estimatedOutputSizeMb / 1024).toFixed(2)} GB`
                        : `${estimatedOutputSizeMb.toFixed(1)} MB`} based on selected bitrates; actual size may vary.`}</span>
                    <small>Quality controls encoding speed; resolution, frame rate and monthly exports are plan-limited.</small>
                  </div>}
                  {monthlyExportLimitReached && <small className="export-limit-warning">
                    Monthly exports used. View Plans & usage to check available plans.
                  </small>}
                  {!availableResolutions.length && <small className="privacy-note">Checking local FFmpeg capabilities…</small>}
                </div>
                <div className="export-callout">
                  <span><b>{busy ? `Rendering · ${exportProgress}%` : 'Ready to render?'}</b><small>{busy ? 'Keep Dreamer AI open while the local render completes.' : 'Rendered locally with the available FFmpeg encoders.'}</small></span>
                  <button className="button-primary" disabled={busy || !usage || !availableResolutions.length || !availableCodecs.length
                    || exportPlanLimitExceeded || monthlyExportLimitReached}
                    onClick={renderVideo}>{busy ? <span className="spinner"/> : <ArrowDownToLine size={15}/>}
                    {busy ? 'Rendering' : monthlyExportLimitReached ? 'Monthly limit reached' : 'Export MP4'}</button>
                </div>
                {busy && <div className="render-progress"><span style={{width: `${exportProgress}%`}}/></div>}
              </aside>
            </div>
            <section className="surface-card timeline-editor">
              <div className="timeline-toolbar">
                <div><p className="overline">EDITABLE TIMELINE</p><h2>Arrange your captions</h2></div>
                <div className="timeline-actions">
                  <button className="icon-button" disabled={!undoStack.length} onClick={undoEdit} title="Undo (Ctrl+Z)"><Undo2 size={15}/></button>
                  <button className="icon-button" disabled={!redoStack.length} onClick={redoEdit} title="Redo (Ctrl+Y)"><Redo2 size={15}/></button>
                  <span className="zoom-label">ZOOM</span><button className="icon-button" onClick={() => setZoom(value => Math.max(0.5, Number((value - 0.25).toFixed(2))))} aria-label="Zoom out"><Minus size={14}/></button>
                  <input aria-label="Timeline zoom" type="range" min=".5" max="4" step=".25" value={zoom} onChange={event => setZoom(Number(event.target.value))}/>
                  <button className="icon-button" onClick={() => setZoom(value => Math.min(4, Number((value + 0.25).toFixed(2))))} aria-label="Zoom in"><Plus size={14}/></button>
                  <span className="timeline-duration">{formatDuration(duration)}</span>
                </div>
              </div>
              <div className="timeline-viewport" ref={timelineViewport} onScroll={event => setTimelineScrollLeft(event.currentTarget.scrollLeft)}>
                <div className="timeline-canvas" style={{width: timelineWidth}} onClick={seekFromTimeline}>
                  <div className="timeline-ruler" style={{marginLeft: timelineLabelWidth}}>
                    {Array.from({length: Math.min(160, Math.ceil(duration / rulerStep) + 1)}, (_, tick) => tick * rulerStep)
                      .filter(time => time <= duration + rulerStep / 2)
                      .map(time => <span className="timeline-tick" key={time} style={{left: time * pixelsPerSecond}}>{time.toFixed(0)}s</span>)}
                  </div>
                  <div className="timeline-rows">
                    <div className="timeline-track"><span className="track-label"><Film size={13}/> Video</span><div className="video-timeline-clip" style={{width: Math.max(28, duration * pixelsPerSecond - 8)}}><Film size={13}/><span>{file.name}</span></div></div>
                    <div className="timeline-track"><span className="track-label"><Volume2 size={13}/> Audio</span><div className="audio-timeline-clip" style={{width: Math.max(28, duration * pixelsPerSecond - 8)}}><span className="audio-waveform"/>
                      {silences.map((silence, index) => <i key={index} className="silence-marker" title={`Detected silence ${silence.start.toFixed(1)}–${silence.end.toFixed(1)}s`} style={{left: `${Math.min(100, silence.start / Math.max(1, duration) * 100)}%`, width: `${Math.max(.15, (silence.end - silence.start) / Math.max(1, duration) * 100)}%`}}/>)}
                    </div></div>
                    <div className="timeline-track caption-track"><span className="track-label"><Captions size={13}/> Captions</span><div className="caption-timeline-lane" style={{width: Math.max(28, duration * pixelsPerSecond - 8)}}>
                      {visibleTimelineWords.map(index => {
                        const word = captions[index]
                        return <div key={`${index}-${word.start}`} role="button" tabIndex={0}
                          aria-label={`Caption ${word.word}, ${word.start.toFixed(2)} to ${word.end.toFixed(2)} seconds`}
                          className={`timeline-word-block ${index === selectedWord ? 'timeline-word-selected' : ''} ${index === activeWordIndex ? 'timeline-word-active' : ''}`}
                          style={{left: word.start * pixelsPerSecond, width: Math.max(5, (word.end - word.start) * pixelsPerSecond)}}
                          onPointerDown={event => {
                            const dragHandle = (event.target as HTMLElement).closest<HTMLElement>('[data-drag]')
                            beginWordDrag(index, (dragHandle?.dataset.drag as DragState['action']) || 'move', event)
                          }}
                          onPointerMove={moveWordDrag} onPointerUp={endWordDrag} onPointerCancel={endWordDrag}
                          onClick={event => {
                            event.stopPropagation()
                            setSelectedWord(index)
                            setPreviewTime(word.start)
                            if (video.current) video.current.currentTime = word.start
                          }}
                          onKeyDown={event => {
                            if (event.key === 'Enter' || event.key === ' ') {
                              event.preventDefault()
                              setSelectedWord(index)
                              setPreviewTime(word.start)
                              if (video.current) video.current.currentTime = word.start
                            }
                          }}>
                          <span className="word-resize-handle resize-start" data-drag="resize-start"/>
                          <span className="timeline-word-label">{word.word}</span>
                          <span className="word-resize-handle resize-end" data-drag="resize-end"/>
                        </div>
                      })}
                    </div></div>
                    <i className="timeline-playhead" style={{left: timelineLabelWidth + previewTime * pixelsPerSecond}}/>
                  </div>
                </div>
              </div>
              <div className="timeline-footer"><span>Drag word blocks to retime · Drag either edge to resize</span><span>{timelineScrollLeft > 0 ? `${Math.round(timelineScrollLeft / pixelsPerSecond)}s viewport` : `${visibleTimelineWords.length} visible blocks`}</span></div>
            </section>
            {!!exportJobs.length && <section className="surface-card export-history">
              <div className="section-title"><div><p className="overline">LOCAL RENDER QUEUE</p><h2>Recent exports</h2></div><span className="history-note">Jobs are stored on this device</span></div>
              <div className="export-job-list">{exportJobs.slice(0, 5).map(job => <div className="export-job-row" key={job.id}>
                <span className={`job-status-dot job-${job.status}`}/><b>{job.id.slice(0, 8)}</b><span>{job.status}</span>
                {job.status === 'running' && <span className="job-progress-text">{job.progress}%</span>}
                {job.error && <small className="job-error">{job.error}</small>}
                {job.status === 'completed' && job.output_ready && <button className="text-button job-download" disabled={downloadingJobId === job.id} onClick={() => void downloadJob(job)}>
                  {downloadingJobId === job.id ? 'Preparing…' : 'Download MP4'}
                </button>}
              </div>)}</div>
            </section>}
          </>}
        </section>}
      </main>
      <footer className="app-footer"><span>Dreamer AI <i>·</i> Creative caption studio</span><span>Private account workspace · Project data is persistent</span></footer>
    </div>
    {toast && <div className={`toast toast-${toast.kind}`} role="status"><span className="toast-indicator">{toast.kind === 'success' ? <Check size={15}/> : toast.kind === 'error' ? '!' : <Sparkles size={14}/>}</span>{toast.text}<button onClick={() => setToast(null)} aria-label="Dismiss notification">×</button></div>}
  </div>
}

function MetricCard({icon: Icon, label, value, detail, accent}: {
  icon: LucideIcon; label: string; value: string; detail: string; accent: string
}) {
  return <article className="metric-card surface-card"><div className={`metric-icon ${accent}`}><Icon size={17}/></div>
    <span className="metric-label">{label}</span><strong title={value}>{value}</strong><small>{detail}</small></article>
}

function WorkflowStep({number, title, detail, done}: {number: string; title: string; detail: string; done: boolean}) {
  return <div className={`workflow-step ${done ? 'step-done' : ''}`}><span className="workflow-number">{done ? <Check size={13}/> : number}</span>
    <span><b>{title}</b><small>{detail}</small></span><i/></div>
}

function RangeField({label, value, min, max, suffix, step = 1, onChange}: {
  label: string; value: number; min: number; max: number; suffix: string; step?: number; onChange(value: number): void
}) {
  return <label className="range-field"><span>{label}<output>{value}{suffix}</output></span>
    <input type="range" min={min} max={max} step={step} value={value} onChange={event => onChange(Number(event.target.value))}/></label>
}

function ColorField({label, value, disabled = false, onChange}: {
  label: string; value: string; disabled?: boolean; onChange(value: string): void
}) {
  return <label className="color-field"><span>{label}</span><input type="color" disabled={disabled} value={`#${value}`} onChange={event => onChange(event.target.value.slice(1).toUpperCase())}/></label>
}

function AuthScreen({view, email, password, displayName, termsAccepted, rememberMe,
  googleConfigured, busy, error, message, theme, onSubmit, onEmailChange, onPasswordChange,
  onNameChange, onTermsAcceptedChange, onRememberMeChange, onGoogleSignIn, onViewChange,
  onThemeToggle}: {
  view: AuthView
  email: string
  password: string
  displayName: string
  termsAccepted: boolean
  rememberMe: boolean
  googleConfigured: boolean
  busy: boolean
  error: string
  message: string
  theme: 'dark' | 'light'
  onSubmit(event: FormEvent<HTMLFormElement>): void
  onEmailChange(value: string): void
  onPasswordChange(value: string): void
  onNameChange(value: string): void
  onTermsAcceptedChange(value: boolean): void
  onRememberMeChange(value: boolean): void
  onGoogleSignIn(): void
  onViewChange(view: AuthView): void
  onThemeToggle(): void
}) {
  const [showPassword, setShowPassword] = useState(false)
  const [confirmPassword, setConfirmPassword] = useState('')
  const [confirmError, setConfirmError] = useState('')
  const [termsError, setTermsError] = useState('')
  const isRegister = view === 'register'
  const isForgot = view === 'forgot'
  const isReset = view === 'reset'
  const showOAuth = googleConfigured && !isForgot && !isReset
  const strength = [
    password.length >= 12,
    /[a-z]/.test(password) && /[A-Z]/.test(password),
    /\d/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ].filter(Boolean).length
  const strengthLabels = ['Add 12+ characters', 'Weak', 'Fair', 'Good', 'Strong']
  const title = isRegister ? 'Create your account'
    : isForgot ? 'Reset your password'
      : isReset ? 'Choose a new password' : 'Welcome back'
  const description = isRegister ? 'Your projects, captions, and exports—together in one private workspace.'
    : isForgot ? 'We’ll email a secure, time-limited password reset link.'
      : isReset ? 'Choose a strong password to secure your account.'
        : 'Sign in to continue creating with Dreamer AI.'
  function submitForm(event: FormEvent<HTMLFormElement>) {
    if (isRegister && password !== confirmPassword) {
      event.preventDefault()
      setConfirmError('Your passwords do not match.')
      return
    }
    if (isRegister && !termsAccepted) {
      event.preventDefault()
      setTermsError('Accept the terms and privacy policy to continue.')
      return
    }
    setConfirmError('')
    setTermsError('')
    onSubmit(event)
  }
  return <div className="auth-page" data-theme={theme}>
    <header className="auth-topbar">
      <button className="brand-lockup auth-brand" type="button" aria-label="Dreamer AI">
        <span className="brand-mark"><Sparkles size={18}/></span>
        <span className="brand-name">dreamer<span>AI</span><small>CREATOR STUDIO</small></span>
      </button>
      <button className="icon-button theme-toggle" title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
        onClick={onThemeToggle}>{theme === 'dark' ? <Sun size={17}/> : <Moon size={17}/>}</button>
    </header>
    <main className={`auth-layout ${isForgot || isReset ? 'auth-recovery-layout' : ''}`}>
      <section className="auth-story" aria-label="Dreamer AI creative studio">
        <div className="auth-story-glow auth-glow-one"/>
        <div className="auth-story-glow auth-glow-two"/>
        <p className="auth-story-kicker"><span/> THE CREATIVE STUDIO FOR YOUR NEXT BIG IDEA</p>
        <h1>Create.<br/>Caption.<br/><span>Inspire.</span></h1>
        <p className="auth-story-copy">Your AI-powered creative studio for professional video captions and editing.</p>
        <div className="auth-visual" aria-hidden="true">
          <div className="auth-visual-orbit orbit-one"/>
          <div className="auth-visual-orbit orbit-two"/>
          <div className="auth-visual-window">
            <div className="auth-visual-top"><i/><i/><i/><span>CAPTION STUDIO</span><AudioLines size={13}/></div>
            <div className="auth-visual-stage">
              <div className="auth-stage-sun"/>
              <div className="auth-stage-horizon"/>
              <div className="auth-stage-word"><span>MAKE</span><b>IT</b><em>MATTER.</em></div>
              <div className="auth-stage-caption"><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/></div>
            </div>
            <div className="auth-visual-footer"><span><i/> AI TRANSCRIPTION</span><span>00:08 / 00:24</span></div>
          </div>
          <span className="auth-float-chip chip-sparkle"><Sparkles size={15}/></span>
          <span className="auth-float-chip chip-caption"><Captions size={15}/> WORD BY WORD</span>
        </div>
        <div className="auth-story-foot"><LockKeyhole size={14}/> Your work, your words, your private workspace.</div>
      </section>
      <section className="auth-panel">
        <div className="auth-card">
          <span className="auth-icon"><UserRound size={19}/></span>
          <p className="overline">{isRegister ? 'START CREATING' : isForgot || isReset ? 'ACCOUNT RECOVERY' : 'WELCOME BACK'}</p>
          <h2>{title}</h2><p className="auth-description">{description}</p>
          {showOAuth && <button className="auth-google" type="button" disabled={busy || (isRegister && !termsAccepted)}
            onClick={onGoogleSignIn}><GoogleMark/> Continue with Google</button>}
          {showOAuth && <div className="auth-divider"><span/>or continue with email<span/></div>}
          <form onSubmit={submitForm}>
            {isRegister && <label className="auth-field">FULL NAME
              <span className="auth-input-wrap"><UserRound size={15}/><input autoComplete="name" required value={displayName}
                onChange={event => onNameChange(event.target.value)} maxLength={120} placeholder="Your name"/></span>
            </label>}
            {!isReset && <label className="auth-field">EMAIL ADDRESS
              <span className="auth-input-wrap"><Mail size={15}/><input type="email" autoComplete="email" required
                value={email} onChange={event => onEmailChange(event.target.value)} placeholder="you@example.com"/></span>
            </label>}
            {!isForgot && <label className="auth-field">{isReset ? 'NEW PASSWORD' : 'PASSWORD'}
              <span className="auth-input-wrap"><LockKeyhole size={15}/><input type={showPassword ? 'text' : 'password'}
                autoComplete={isRegister || isReset ? 'new-password' : 'current-password'}
                minLength={isForgot ? undefined : 12} maxLength={128} required value={password}
                onChange={event => onPasswordChange(event.target.value)} placeholder="At least 12 characters"/>
                <button className="password-visibility" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword(value => !value)}>{showPassword ? <EyeOff size={16}/> : <Eye size={16}/>}</button>
              </span>
              {isRegister && <div className="password-strength" aria-live="polite">
                <span className="strength-bars">{[1, 2, 3, 4].map(level => <i key={level} className={strength >= level ? `strength-${strength}` : ''}/>)}</span>
                <small>{password ? strengthLabels[strength] : 'Use at least 12 characters'}</small>
              </div>}
            </label>}
            {isRegister && <label className="auth-field">CONFIRM PASSWORD
              <span className="auth-input-wrap"><LockKeyhole size={15}/><input type={showPassword ? 'text' : 'password'}
                autoComplete="new-password" minLength={12} maxLength={128} required value={confirmPassword}
                aria-invalid={Boolean(confirmError)} onChange={event => {
                  setConfirmPassword(event.target.value)
                  setConfirmError('')
                }} placeholder="Re-enter your password"/></span>
              {confirmError && <small className="auth-inline-error">{confirmError}</small>}
            </label>}
            {isRegister && <div className="auth-terms">
              <input id="auth-terms" type="checkbox" checked={termsAccepted} onChange={event => {
                onTermsAcceptedChange(event.target.checked)
                setTermsError('')
              }}/>
              <label htmlFor="auth-terms">I agree to Dreamer AI’s Terms of Service and Privacy Policy.</label>
              {termsError && <small className="auth-inline-error">{termsError}</small>}
            </div>}
            {error && <p className="auth-alert auth-error" role="alert">{error}</p>}
            {message && <p className="auth-alert auth-message" role="status">{message}</p>}
            <div className="auth-form-meta">
              {!isRegister && !isForgot && !isReset && <label className="auth-remember">
                <input type="checkbox" checked={rememberMe} onChange={event => onRememberMeChange(event.target.checked)}/>
                <span>Remember me</span>
              </label>}
              {!isRegister && !isForgot && !isReset && <button className="auth-text-button" type="button" onClick={() => onViewChange('forgot')}>Forgot password?</button>}
            </div>
            <button className="button-primary auth-submit" disabled={busy}>
              {busy ? <span className="spinner"/> : isForgot || isReset ? <Mail size={16}/> : isRegister ? <Sparkles size={16}/> : <LockKeyhole size={15}/>}
              {busy ? 'Please wait…' : isRegister ? 'Create account' : isForgot ? 'Send reset link' : isReset ? 'Update password' : 'Sign in'}
              {!busy && !isForgot && !isReset && <ArrowRight size={16}/>}
            </button>
          </form>
          {!isForgot && !isReset && <div className="auth-switch">
            {isRegister ? 'Already have an account?' : 'New to Dreamer AI?'}
            <button type="button" onClick={() => onViewChange(isRegister ? 'login' : 'register')}>{isRegister ? 'Sign in' : 'Create an account'}</button>
          </div>}
          {(isForgot || isReset) && <button className="auth-back" type="button" onClick={() => onViewChange('login')}><ArrowLeft size={14}/> Back to sign in</button>}
          <div className="auth-security-note"><LockKeyhole size={13}/> Argon2 password hashing · Protected, CSRF-checked sessions</div>
        </div>
        <footer className="auth-footer">© Dreamer AI · Made for creators, everywhere.</footer>
      </section>
    </main>
  </div>
}

function GoogleMark() {
  return <svg className="google-mark" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" transform="translate(0 2) scale(.96)"/>
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94a11.05 11.05 0 0 1-4.8 7.24l7.73 5.99c4.51-4.17 7.11-10.31 7.11-17.7z"/>
    <path fill="#FBBC05" d="M10.53 28.59a14.4 14.4 0 0 1-.76-4.59c0-1.59.27-3.12.76-4.59l-7.98-6.19A23.9 23.9 0 0 0 0 24c0 3.87.93 7.52 2.56 10.78l7.97-6.19z" transform="translate(1 0)"/>
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.9-5.77l-7.73-5.99c-2.14 1.45-4.89 2.3-8.17 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" transform="translate(0 -2) scale(.96)"/>
  </svg>
}

function PalettePicker({value, onChange}: {value: PaletteName; onChange(value: PaletteName): void}) {
  const [open, setOpen] = useState(false)
  const selected = paletteOptions.find(option => option.id === value) || paletteOptions[1]
  return <div className="palette-picker">
    <span className="field-label">RAINBOW PALETTE</span>
    <button className="palette-picker-trigger" type="button" aria-haspopup="listbox" aria-expanded={open}
      onClick={() => setOpen(current => !current)}>
      <span className="palette-swatches">{palettes[value].slice(0, 4).map(color =>
        <i key={color} style={{backgroundColor: `#${color}`}}/> )}</span>
      <b>{selected.name}</b><ChevronDown size={15}/>
    </button>
    {open && <div className="palette-picker-menu" role="listbox" aria-label="Rainbow palette">
      {paletteOptions.map(option => <button key={option.id} type="button" role="option"
        aria-selected={value === option.id} className={value === option.id ? 'palette-choice active' : 'palette-choice'}
        onClick={() => {onChange(option.id); setOpen(false)}}>
        <span className="palette-swatches">{palettes[option.id].slice(0, 4).map(color =>
          <i key={color} style={{backgroundColor: `#${color}`}}/> )}</span>
        <span>{option.name}</span>{value === option.id && <Check size={14}/>}
      </button>)}
    </div>}
  </div>
}

function FontPicker({fonts, value, weight, fallbackFamily, language, onChange}: {
  fonts: typeof fontRegistry
  value: string
  weight: number
  fallbackFamily: string
  language: string
  onChange(family: string, weight: number): void
}) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All Fonts')
  const [loadError, setLoadError] = useState('')
  const [fontLoading, setFontLoading] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const previewFont = fonts.find(font => font.family === value)
    || fonts.find(font => font.family === fallbackFamily)
  const availableWeight = previewFont?.weights.reduce((closest, candidate) =>
    Math.abs(candidate - weight) < Math.abs(closest - weight) ? candidate : closest, previewFont.weights[0]) || weight
  const filteredFonts = fonts.filter(font =>
    (category === 'All Fonts' || font.categories.includes(category))
    && font.family.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  )

  useEffect(() => {
    if (!previewFont) return
    let active = true
    setLoadError('')
    setFontLoading(true)
    const linkId = `dreamer-font-${previewFont.id}`
    let link = document.getElementById(linkId) as HTMLLinkElement | null
    let stylesheetReady: Promise<void>
    if (!link) {
      link = document.createElement('link')
      link.id = linkId
      link.rel = 'stylesheet'
      link.href = fontStylesheetUrl(previewFont)
      stylesheetReady = new Promise((resolve, reject) => {
        link!.addEventListener('load', () => resolve(), {once: true})
        link!.addEventListener('error', () => reject(new Error('Font stylesheet failed to load.')), {once: true})
      })
      document.head.appendChild(link)
    } else if (link.sheet) {
      stylesheetReady = Promise.resolve()
    } else {
      stylesheetReady = new Promise((resolve, reject) => {
        link!.addEventListener('load', () => resolve(), {once: true})
        link!.addEventListener('error', () => reject(new Error('Font stylesheet failed to load.')), {once: true})
      })
    }
    const timeout = window.setTimeout(() => {
      if (active) {
        setLoadError(`Could not load ${previewFont.family}; check your internet connection.`)
        setFontLoading(false)
      }
    }, 10000)
    void stylesheetReady.then(() =>
      document.fonts.load(`${availableWeight} 28px "${previewFont.family}"`, previewFont.preview_text),
    )
      .then(faces => {
        window.clearTimeout(timeout)
        if (active && !faces.length) {
          setLoadError(`The ${previewFont.family} font did not load. Check your internet connection.`)
          setFontLoading(false)
        } else if (active) {
          setFontLoading(false)
        }
      })
      .catch(() => {
        window.clearTimeout(timeout)
        if (active) {
          setLoadError(`The ${previewFont.family} font did not load. Check your internet connection.`)
          setFontLoading(false)
        }
      })
    return () => {
      active = false
      window.clearTimeout(timeout)
    }
  }, [availableWeight, previewFont])

  useEffect(() => {
    function closeOnOutsideClick(event: PointerEvent) {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) setOpen(false)
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', closeOnOutsideClick)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutsideClick)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [])

  function chooseFont(font: typeof fontRegistry[number]) {
    const nextWeight = font.weights.reduce((closest, candidate) =>
      Math.abs(candidate - weight) < Math.abs(closest - weight) ? candidate : closest, font.weights[0])
    onChange(font.family, nextWeight)
    setSearch('')
    setOpen(false)
  }

  return <div className="font-picker" ref={rootRef}>
    <span className="field-label">FONT FAMILY</span>
    <button className="font-picker-trigger" type="button" aria-haspopup="dialog" aria-expanded={open}
      onClick={() => setOpen(current => !current)}>
      <span className="font-picker-selected" style={{fontFamily: `"${previewFont?.family || fallbackFamily}", sans-serif`, fontWeight: availableWeight}}>
        {value === 'auto' ? `Auto · ${previewFont?.family || fallbackFamily}` : value}
      </span>
      <ChevronDown size={15}/>
    </button>
    {open && <div className="font-picker-menu" role="dialog" aria-label="Choose a caption font">
      <label className="font-picker-search"><Search size={14}/><input autoFocus aria-label="Search compatible fonts" value={search}
        onChange={event => setSearch(event.target.value)} placeholder="Search fonts…"/></label>
      <div className="font-category-list" aria-label="Font categories">
        {fontCategories.map(item => <button key={item} type="button"
          className={category === item ? 'font-category active' : 'font-category'}
          onClick={() => setCategory(item)}>{item}</button>)}
      </div>
      <div className="font-picker-results" role="listbox" aria-label={`${language.toUpperCase()} compatible fonts`}>
        <button type="button" role="option" aria-selected={value === 'auto'}
          className={value === 'auto' ? 'font-option selected' : 'font-option'}
          onClick={() => {
            const fallback = fonts.find(font => font.family === fallbackFamily)
            const nextWeight = fallback?.weights.reduce((closest, candidate) =>
              Math.abs(candidate - weight) < Math.abs(closest - weight) ? candidate : closest, fallback.weights[0]) || weight
            onChange('auto', nextWeight)
            setSearch('')
            setOpen(false)
          }}>
          <span className="font-option-copy"><b>Script-matched fallback</b><small>Recommended for {language.toUpperCase()}</small></span>
          {value === 'auto' && <Check size={14}/>}
        </button>
        {filteredFonts.map(font => <button key={font.id} type="button" role="option"
          aria-selected={value === font.family}
          className={value === font.family ? 'font-option selected' : 'font-option'}
          onClick={() => chooseFont(font)}>
          <span className="font-option-copy">
            <b>{font.family}</b>
            <small>{font.categories.filter(item => item !== 'English' && item !== 'Hindi').join(' · ') || (font.categories.includes('Hindi') ? 'Hindi' : 'English')}</small>
          </span>
          {value === font.family && <Check size={14}/>}
        </button>)}
        {!filteredFonts.length && <span className="font-picker-empty">No compatible fonts match this search.</span>}
      </div>
      <div className="font-picker-preview">
        <span>LIVE PREVIEW{fontLoading ? ' · LOADING FONT' : ''}</span>
        <b style={{fontFamily: `"${previewFont?.family || fallbackFamily}", sans-serif`, fontWeight: availableWeight}}>
          {previewFont?.preview_text || 'Dreamer AI'}
        </b>
      </div>
    </div>}
    {loadError && <small className="font-load-error" role="status">{loadError}</small>}
  </div>
}

function TemplateCard({item, active, onSelect}: {
  item: CaptionTemplate; active: boolean; onSelect(): void
}) {
  return <button className={`gallery-card ${active ? 'gallery-active' : ''}`} onClick={onSelect}>
    <span className={`template-art art-${item.id}`}>
      <span className="template-art-label">PREVIEW</span>
      <span className={`template-sample sample-${item.id} ${animationClass[item.animation] || ''} ${item.id === 'cinematic-gradient' || item.id === 'motivational' ? 'sample-gradient' : ''}`}
        style={{color: `#${item.highlight_color}`, backgroundImage: `linear-gradient(100deg,#${item.gradient_start},#${item.gradient_end})`, animationDuration: '2.8s', animationIterationCount: 'infinite', animationDelay: '.4s'}}>Your words</span>
      <span className="art-play"><Play size={13} fill="currentColor"/></span>
    </span>
    <span className="gallery-card-copy"><span><b>{item.name}</b>{active && <i className="selected-tag">SELECTED</i>}</span><small>{item.description}</small></span>
    <span className="gallery-apply">{active ? 'Selected' : 'Use style'} <ArrowRight size={14}/></span>
  </button>
}
