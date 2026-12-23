import type { Metadata } from 'next'
import PaginaLegal from '@components/Discipulei/Legal/PaginaLegal'
import { lerTextoLegal } from '@/lib/discipulei/legalServidor'
import pt from '@/locales/pt.json'

// Público e indexável: fica fora de (withmenu), então não passa pelo shell nem pelo login.
export const metadata: Metadata = {
  title: pt.legal.titulo_privacidade,
  description:
    'Como o Discipulei trata os seus dados pessoais: o que coletamos, por quê, por quanto tempo e quais são os seus direitos.',
}

export default function Page() {
  const { versao, vigenteDesde, corpo } = lerTextoLegal('privacidade')
  return (
    <PaginaLegal
      titulo={pt.legal.titulo_privacidade}
      versao={versao}
      vigenteDesde={vigenteDesde}
      corpo={corpo}
      rotuloVersao={pt.legal.versao_vigente}
      rotuloVoltar={pt.legal.voltar}
    />
  )
}
