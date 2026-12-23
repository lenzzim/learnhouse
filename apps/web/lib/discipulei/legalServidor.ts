import fs from 'node:fs'
import path from 'node:path'
import { lerCabecalho } from '@/lib/discipulei/legal'

/** Lê um texto legal versionado (content/legal/*.md) no servidor. */
export function lerTextoLegal(nome: 'termos' | 'privacidade') {
  const md = fs.readFileSync(path.join(process.cwd(), 'content/legal', nome + '.md'), 'utf8')
  return lerCabecalho(md)
}
