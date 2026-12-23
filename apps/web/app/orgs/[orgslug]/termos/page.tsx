import type { Metadata } from 'next'
import PaginaLegal from '@components/Discipulei/Legal/PaginaLegal'
import { lerTextoLegal } from '@/lib/discipulei/legalServidor'
import pt from '@/locales/pt.json'

// Público e indexável: fica fora de (withmenu), então não passa pelo shell nem pelo login.
export const metadata: Metadata = {
  title: pt.legal.titulo_termos,
  description:
    'Regras para usar o Discipulei: quem pode usar, conduta, conteúdo e exclusão da conta.',
}

export default function Page() {
  const { versao, vigenteDesde, corpo } = lerTextoLegal('termos')
  return (
    <PaginaLegal
      titulo={pt.legal.titulo_termos}
      versao={versao}
      vigenteDesde={vigenteDesde}
      corpo={corpo}
      rotuloVersao={pt.legal.versao_vigente}
      rotuloVoltar={pt.legal.voltar}
    />
  )
}
