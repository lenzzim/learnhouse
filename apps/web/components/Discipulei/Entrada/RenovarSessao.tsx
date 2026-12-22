'use client'

/**
 * Membro com o access token vencido e o cookie de refresh ainda válido
 * (sessão "unresolved" no servidor). O servidor não renova (queimaria o
 * token, ver lib/auth/server.ts). Esta tela pede a renovação pela API do
 * AuthContext (`refreshSession(true)`, que passa por /api/auth/refresh e
 * grava o cookie novo) e, com um token novo em mãos, recarrega a rota uma
 * vez: o servidor então mostra o conteúdo, ou manda ao login se a sessão
 * acabou. Limitada: no máximo MAX_TENTATIVAS_RENOVACAO renovações e
 * LIMITE_RENOVACAO_MS de espera; depois mostra "Entrar" com volta para a
 * página. A decisão é `proximaAcaoRenovacao` (pura, testada). Nunca mostra
 * conteúdo: só a espera ou o link.
 */

import { useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { useAuth } from '@components/Contexts/AuthContext'
import PageLoading from '@components/Objects/Loaders/PageLoading'
import { BOTAO_PRIMARIO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import {
  ESPERA_RECARGA_MS,
  destinoLogin,
  proximaAcaoRenovacao,
} from '@/lib/discipulei/entrada'

export default function RenovarSessao() {
  const { t } = useTranslation()
  const router = useRouter()
  const { status, accessToken, refreshSession } = useAuth()

  const inicio = useRef(Date.now())
  // Token que o cliente já tinha ao chegar aqui: com ele o servidor não leu a
  // sessão, então não serve para recarregar.
  const tokenInicial = useRef(accessToken)
  const ultimaAcao = useRef<string | null>(null)

  const [agora, setAgora] = useState(() => Date.now())
  const [tentativas, setTentativas] = useState(0)
  const [emAndamento, setEmAndamento] = useState(false)
  const [tokenNovo, setTokenNovo] = useState<string | null>(null)
  const [recarregadoCom, setRecarregadoCom] = useState<string | null>(null)
  const [recarregouEm, setRecarregouEm] = useState<number | null>(null)
  const [destino, setDestino] = useState(() => destinoLogin('/'))

  useEffect(() => {
    setDestino(destinoLogin(`${window.location.pathname}${window.location.search}`))
  }, [])

  // Relógio para os limites de tempo.
  useEffect(() => {
    const id = setInterval(() => setAgora(Date.now()), 500)
    return () => clearInterval(id)
  }, [])

  // O AuthContext pode renovar sozinho (início ou intervalo): um token
  // diferente do que havia na chegada também vale para recarregar.
  useEffect(() => {
    if (accessToken && accessToken !== tokenInicial.current) setTokenNovo(accessToken)
  }, [accessToken])

  const acao = proximaAcaoRenovacao({
    status,
    tentativas,
    emAndamento,
    aguardandoRecarga: recarregouEm !== null && agora - recarregouEm < ESPERA_RECARGA_MS,
    tokenNovo,
    recarregadoCom,
    decorridoMs: agora - inicio.current,
  })

  useEffect(() => {
    // Uma vez por passo (o modo estrito do React roda efeitos duas vezes).
    const chave = `${acao}:${tentativas}:${tokenNovo ?? ''}`
    if (ultimaAcao.current === chave) return
    ultimaAcao.current = chave

    if (acao === 'renovar') {
      setEmAndamento(true)
      setTentativas((n) => n + 1)
      refreshSession(true)
        .then((token) => {
          if (token && token !== tokenInicial.current) setTokenNovo(token)
        })
        .catch(() => {})
        .finally(() => setEmAndamento(false))
    } else if (acao === 'recarregar') {
      setRecarregadoCom(tokenNovo)
      setRecarregouEm(Date.now())
      router.refresh()
    }
  }, [acao, tentativas, tokenNovo, refreshSession, router])

  if (acao !== 'entrar') return <PageLoading />

  return (
    <main className="mx-auto w-full max-w-md px-4 pb-12 pt-16 text-center">
      <h1 className="text-2xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('entrada.sessao_titulo')}
      </h1>
      <p className="mt-2 text-sm text-[var(--text-2)]">{t('entrada.sessao_descricao')}</p>
      <a href={destino} className={`${BOTAO_PRIMARIO} mt-6 min-h-11 px-6 text-sm`}>
        {t('entrada.entrar')}
      </a>
    </main>
  )
}
