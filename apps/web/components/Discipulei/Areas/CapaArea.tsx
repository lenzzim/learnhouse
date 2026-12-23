import React from 'react'
import { CORES } from '@/lib/communities/areas'
import { ICONES_AREA } from './iconesArea'

/**
 * Capa padrão da área (N59): 16:9, sem rede e sem foto. Mesmo molde P&B da
 * capa automática (nome em serifa sobre linhas de papel pautado), com o fundo
 * na cor da área e o ícone no centro. O essencial (ícone e nome) fica dentro
 * do quadrado central (altura x altura), que é o que o app corta. Texto
 * branco sobre as cores da paleta tem contraste AA (conferido em teste).
 * Sem `cor`, usa o fundo neutro do tema.
 */
export function CapaArea({
  nome,
  cor,
  icone,
  className = '',
}: {
  nome: string
  cor?: string | null
  icone?: string | null
  className?: string
}) {
  const fundo = cor ? CORES[cor] : undefined
  const Icone = icone ? ICONES_AREA[icone] : undefined
  const linhas = fundo ? 'rgba(255,255,255,0.14)' : 'var(--line)'
  const estilo: React.CSSProperties = {
    backgroundColor: fundo ?? 'var(--surface)',
    backgroundImage:
      `repeating-linear-gradient(0deg, transparent 0, transparent 13px, ${linhas} 13px, ${linhas} 14px)`,
  }
  const cabecalho = fundo ? 'text-white' : 'text-[var(--text)]'

  return (
    <div
      aria-hidden="true"
      className={`relative flex h-full w-full items-center justify-center overflow-hidden ${cabecalho} ${className}`}
      style={estilo}
    >
      {/* Quadrado central: altura x altura. */}
      <div className="flex aspect-square h-full flex-col items-center justify-center gap-2 px-4 text-center">
        {Icone && <Icone size={32} strokeWidth={1.5} aria-hidden="true" className="shrink-0" />}
        <span
          className="line-clamp-3 text-xl leading-tight"
          style={{ fontFamily: "var(--font-serif), Georgia, 'Times New Roman', serif", textWrap: 'balance' as any }}
          dir="auto"
        >
          {nome}
        </span>
      </div>
    </div>
  )
}

export default CapaArea
