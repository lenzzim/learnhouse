import type { Metadata } from 'next'
import PaginaLegal from '@components/Discipulei/Legal/PaginaLegal'
import AcaoExcluirConta from '@components/Discipulei/Legal/AcaoExcluirConta'
import pt from '@/locales/pt.json'

// Pública, fora de (withmenu): quem perdeu o acesso também precisa achar o caminho.
export const metadata: Metadata = {
  title: pt.legal.exclusao.titulo,
  description: pt.legal.exclusao.descricao_pagina,
}

export default function Page() {
  const e = pt.legal.exclusao
  const corpo = [
    `# ${e.titulo}`,
    `## ${e.como_funciona}`,
    `1. ${e.passo_1}`,
    `2. ${e.passo_2}`,
    `3. ${e.passo_3}`,
    e.prazo,
  ].join('\n\n')
  return (
    <PaginaLegal
      titulo={e.titulo}
      versao={1}
      vigenteDesde=""
      corpo={corpo}
      rotuloVersao=""
      rotuloVoltar={pt.legal.voltar}
    >
      <AcaoExcluirConta rotuloEntrar={e.entrar} rotuloSemAcesso={e.sem_acesso} />
    </PaginaLegal>
  )
}
