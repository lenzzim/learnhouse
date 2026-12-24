'use client'

/**
 * Texto de um trecho na versão que a pessoa usa no leitor, para os cartões da
 * tela Hoje (passagem e versículo do dia). Vem pelo mesmo caminho do leitor
 * (getVersesComRecuo).
 */

import { useEffect, useState } from 'react'
import { getVersesComRecuo, type Trecho } from '@/lib/biblia/fontes'
import { lerCodigoReferencia } from '@/lib/biblia/referencias'
import { CHAVE_VERSAO_LEITOR, versaoPorId } from '@/lib/biblia/versoes'
import { comPrazo, PRAZO_FONTE_MS, versaoDoCartao } from '@/lib/discipulei/passagem'
import { useBibliaIdioma } from '@components/Biblia/useBibliaIdioma'
import { useAcessoBiblia, useFums } from '@components/Biblia/useFonteBiblia'

export type Texto =
  | { tipo: 'carregando' }
  | { tipo: 'erro' }
  | { tipo: 'pronto'; trecho: Trecho; versao: string; recuou: boolean }

/** O texto na versão da pessoa; se ela falhar, na aberta do idioma. */
export function useTextoDoTrecho(codigo: string | undefined): { versao: string; texto: Texto } {
  const acesso = useAcessoBiblia()
  const { versaoPadrao, versaoAberta, montado } = useBibliaIdioma()
  const [salva, setSalva] = useState<string | null>(null)
  useEffect(() => {
    try {
      setSalva(window.localStorage.getItem(CHAVE_VERSAO_LEITOR))
    } catch {
      // sem armazenamento: fica a padrão
    }
  }, [])
  const versao = versaoDoCartao(salva, versaoPadrao)
  const esperaSessao = versaoPorId(versao)?.fonte === 'licenciada' && acesso.carregandoSessao
  const [texto, setTexto] = useState<Texto>({ tipo: 'carregando' })

  useEffect(() => {
    if (!codigo || !montado || esperaSessao) return
    let vivo = true
    const carregar = async () => {
      const ref = lerCodigoReferencia(codigo)
      if (!ref) throw new Error('referencia_invalida')
      const ler = async (id: string) => {
        const r = await comPrazo(getVersesComRecuo(id, ref, acesso), PRAZO_FONTE_MS)
        if (!r.versos.length) throw new Error('sem_texto')
        return r
      }
      try {
        const r = await ler(versao)
        return { trecho: r, versao: r.recuo?.para ?? versao, recuou: !!r.recuo }
      } catch (erro) {
        if (versao === versaoAberta) throw erro
        return { trecho: await ler(versaoAberta), versao: versaoAberta, recuou: true }
      }
    }
    setTexto({ tipo: 'carregando' })
    carregar()
      .then((r) => vivo && setTexto({ tipo: 'pronto', ...r }))
      .catch(() => vivo && setTexto({ tipo: 'erro' }))
    return () => {
      vivo = false
    }
    // o token entra pela chave `acesso.logado`
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [codigo, versao, versaoAberta, montado, esperaSessao, acesso.logado])

  useFums(texto.tipo === 'pronto' ? [texto.trecho.capitulo.fums] : [])
  return { versao, texto }
}
