import {
  BookOpen,
  Calendar,
  Church,
  Compass,
  Flag,
  Flame,
  HandHeart,
  HeartHandshake,
  Library,
  Lightbulb,
  Megaphone,
  MessageCircleQuestion,
  Mountain,
  PenLine,
  ScrollText,
  Sprout,
  Star,
  Sun,
  Trophy,
  Users,
  type LucideIcon,
} from 'lucide-react'

/**
 * Nome do ícone da área (os mesmos de `ICONES` em lib/communities/areas.ts e
 * de areas.py na API) -> componente do lucide-react. Um teste confere que
 * cada nome existe aqui e que cada componente existe no lucide-react.
 */
export const ICONES_AREA: Record<string, LucideIcon> = {
  'book-open': BookOpen,
  'heart-handshake': HeartHandshake,
  'message-circle-question': MessageCircleQuestion,
  'sun': Sun,
  'users': Users,
  'calendar': Calendar,
  'pen-line': PenLine,
  'church': Church,
  'flame': Flame,
  'sprout': Sprout,
  'compass': Compass,
  'library': Library,
  'scroll-text': ScrollText,
  'mountain': Mountain,
  'star': Star,
  'trophy': Trophy,
  'flag': Flag,
  'hand-heart': HandHeart,
  'lightbulb': Lightbulb,
  'megaphone': Megaphone,
}
