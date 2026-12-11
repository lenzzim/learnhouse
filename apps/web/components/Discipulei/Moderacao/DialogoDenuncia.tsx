'use client'

/**
 * Denunciar post, comentário ou perfil (exigência das lojas para conteúdo de
 * usuário). Uma denúncia por pessoa por item: repetir não duplica. A pessoa
 * denunciada nunca fica sabendo quem denunciou; a confirmação diz o prazo.
 *
 * No motivo "risco de alguém se machucar", quem denuncia vê na hora o CVV 188
 * (ligação gratuita, 24 h), ao escolher e depois de enviar (N53, A2).
 */

import React, { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CheckCircle, Phone } from '@phosphor-icons/react'
import { FolhaInferior } from '@components/Discipulei/Navegacao/FolhaInferior'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO } from '@components/Discipulei/Navegacao/estilos'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import {
  DETALHES_MAX,
  MOTIVOS_DENUNCIA,
  denunciar,
  type MotivoDenuncia,
  type TipoAlvo,
} from '@services/communities/moderacao'

export interface AlvoDenuncia {
  tipo: TipoAlvo
  uuid: string
}

interface Props {
  aberta: boolean
  aoMudar: (aberta: boolean) => void
  alvo: AlvoDenuncia | null
  /** Oferece "Bloquear" na confirmação (quando o alvo tem autor). */
  aoQuererBloquear?: () => void
}

/** Ajuda imediata para quem está em crise (CVV 188, gratuito, 24 h). */
function AjudaCVV() {
  const { t } = useTranslation()
  return (
    <div
      role="note"
      className="rounded-lg border border-[var(--line-strong)] bg-[var(--surface)] px-3 py-3 text-sm leading-relaxed text-[var(--text)]"
    >
      <p className="font-semibold">{t('moderacao.denuncia.cvv_titulo')}</p>
      <p className="mt-1 text-[var(--text-2)]">{t('moderacao.denuncia.cvv_texto')}</p>
      <a href="tel:188" className={`${BOTAO_PRIMARIO} mt-3 inline-flex min-h-11 items-center gap-2 px-4 text-sm`}>
        <Phone size={18} weight="fill" aria-hidden="true" />
        {t('moderacao.denuncia.cvv_ligar')}
      </a>
    </div>
  )
}

export function DialogoDenuncia({ aberta, aoMudar, alvo, aoQuererBloquear }: Props) {
  const { t } = useTranslation()
  const { orgId, token } = useDadosNav()
  const idGrupo = useId()
  const [motivo, setMotivo] = useState<MotivoDenuncia | null>(null)
  const [detalhes, setDetalhes] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [recebida, setRecebida] = useState(false)
  // Cada abertura começa do zero: quem abre troca a `key` e o estado renasce.

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!alvo || !orgId) return
    if (!motivo) {
      setErro(t('moderacao.denuncia.escolha_motivo'))
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      await denunciar(
        orgId,
        { target_type: alvo.tipo, target_uuid: alvo.uuid, reason: motivo, details: detalhes.trim() || null },
        token
      )
      setRecebida(true)
    } catch (err: any) {
      if (err?.status === 429) setErro(t('moderacao.denuncia.devagar'))
      else if (err?.status === 422 && /own/i.test(String(err?.message || ''))) setErro(t('moderacao.denuncia.proprio'))
      else setErro(t('moderacao.denuncia.erro'))
    } finally {
      setEnviando(false)
    }
  }

  const titulo = alvo ? t(`moderacao.denuncia.titulo_${alvo.tipo}`) : t('moderacao.denunciar')

  return (
    <FolhaInferior
      aberta={aberta}
      aoMudar={aoMudar}
      titulo={recebida ? t('moderacao.denuncia.recebida_titulo') : titulo}
      descricao={recebida ? undefined : t('moderacao.denuncia.descricao')}
    >
      {recebida ? (
        <div className="flex flex-col gap-4 pb-2" role="status" aria-live="polite">
          <p className="flex items-start gap-3 text-base leading-relaxed text-[var(--text)]">
            <CheckCircle size={22} weight="fill" aria-hidden="true" className="mt-0.5 shrink-0" />
            <span>{t('moderacao.denuncia.recebida')}</span>
          </p>
          {motivo === 'self_harm' && <AjudaCVV />}
          {aoQuererBloquear && (
            <p className="text-sm leading-snug text-[var(--text-2)]">{t('moderacao.denuncia.recebida_bloquear')}</p>
          )}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            {aoQuererBloquear && (
              <button
                type="button"
                onClick={aoQuererBloquear}
                className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}
              >
                {t('moderacao.bloquear')}
              </button>
            )}
            <button type="button" onClick={() => aoMudar(false)} className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm`}>
              {t('moderacao.denuncia.fechar')}
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={enviar} className="flex flex-col gap-4 pb-2" noValidate>
          <fieldset>
            <legend id={idGrupo} className="text-sm font-medium text-[var(--text)]">
              {t('moderacao.denuncia.motivo')}
            </legend>
            <div role="radiogroup" aria-labelledby={idGrupo} className="mt-2 flex flex-col gap-1.5">
              {MOTIVOS_DENUNCIA.map((m) => {
                const ativo = motivo === m
                return (
                  <label
                    key={m}
                    className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-3 text-sm transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--text)] ${
                      ativo
                        ? 'border-[var(--text)] bg-[var(--surface)] text-[var(--text)]'
                        : 'border-[var(--line)] text-[var(--text-2)] hover:bg-[var(--surface)]'
                    }`}
                  >
                    <input
                      type="radio"
                      name={`${idGrupo}-motivo`}
                      value={m}
                      checked={ativo}
                      onChange={() => {
                        setMotivo(m)
                        setErro(null)
                      }}
                      className="sr-only"
                    />
                    <span
                      aria-hidden="true"
                      className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                        ativo ? 'border-[var(--text)]' : 'border-[var(--line-strong)]'
                      }`}
                    >
                      {ativo && <span className="h-2 w-2 rounded-full bg-[var(--text)]" />}
                    </span>
                    {t(`moderacao.denuncia.motivos.${m}`)}
                  </label>
                )
              })}
            </div>
          </fieldset>

          {motivo === 'self_harm' && <AjudaCVV />}

          <div>
            <label htmlFor={`${idGrupo}-detalhes`} className="block text-sm font-medium text-[var(--text)]">
              {t('moderacao.denuncia.detalhes')}
            </label>
            <textarea
              id={`${idGrupo}-detalhes`}
              dir="auto"
              rows={3}
              maxLength={DETALHES_MAX}
              value={detalhes}
              onChange={(e) => setDetalhes(e.target.value)}
              placeholder={t('moderacao.denuncia.detalhes_placeholder')}
              className={`mt-1 w-full resize-none rounded-lg border border-[var(--line)] bg-[var(--page)] px-3 py-2 text-base text-[var(--text)] focus:border-[var(--line-strong)] sm:text-sm ${FOCO}`}
            />
            <span className="mt-1 block text-end text-xs tabular-nums text-[var(--text-3)]">
              {detalhes.length}/{DETALHES_MAX}
            </span>
          </div>

          {erro && (
            <p role="alert" className="text-sm text-[var(--text)]">
              {erro}
            </p>
          )}

          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={() => aoMudar(false)} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
              {t('moderacao.denuncia.cancelar')}
            </button>
            <button
              type="submit"
              disabled={enviando}
              className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm disabled:opacity-60`}
            >
              {enviando ? t('moderacao.denuncia.enviando') : t('moderacao.denuncia.enviar')}
            </button>
          </div>
        </form>
      )}
    </FolhaInferior>
  )
}

export default DialogoDenuncia
