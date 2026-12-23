import type React from 'react'
import Link from 'next/link'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import 'github-markdown-css/github-markdown-light.css'

/** "2026-12-22" -> "22/12/2026". Valor fora do formato volta como veio. */
export function formatarDataLegal(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  return m ? `${m[3]}/${m[2]}/${m[1]}` : iso
}

/**
 * Página pública de um texto legal (N60): coluna de leitura estreita, sem o
 * shell do app. Server component; os rótulos chegam prontos da página.
 */
export default function PaginaLegal({
  titulo,
  versao,
  vigenteDesde,
  corpo,
  rotuloVersao,
  rotuloVoltar,
  children,
}: {
  titulo: string
  versao: number
  vigenteDesde: string
  corpo: string
  /** "Versão {versao} · em vigor desde {data}" */
  rotuloVersao: string
  rotuloVoltar: string
  /** Conteúdo interativo depois do texto (ex.: a ação de /excluir-conta). */
  children?: React.ReactNode
}) {
  const linhaVersao = rotuloVersao
    .replace('{versao}', String(versao))
    .replace('{data}', formatarDataLegal(vigenteDesde))
  // O título da página já vem do cabeçalho; tira o "# ..." do próprio texto.
  const semTitulo = corpo.replace(/^\s*#\s+.*\r?\n/m, '')
  return (
    <main className="min-h-screen bg-white">
      <div className="mx-auto max-w-2xl px-5 py-10">
        <Link href="/" className="text-sm font-medium text-black/50 transition-colors hover:text-black/80">
          {'← '}
          {rotuloVoltar}
        </Link>
        <h1 className="mt-6 text-3xl font-bold text-black">{titulo}</h1>
        {linhaVersao && <p className="mt-2 text-sm text-black/50">{linhaVersao}</p>}
        <article className="markdown-body mt-8" style={{ background: 'transparent' }}>
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{semTitulo}</ReactMarkdown>
        </article>
        {children && <div className="mt-8">{children}</div>}
      </div>
    </main>
  )
}
