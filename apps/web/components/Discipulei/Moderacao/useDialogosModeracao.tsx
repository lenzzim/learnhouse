'use client'

/**
 * Liga "Denunciar" e "Bloquear" a qualquer menu de três pontinhos. Os diálogos
 * ficam fora do menu (o menu desmonta ao fechar), por isso o hook devolve os
 * dois e quem usa só renderiza `dialogos` em algum lugar do componente.
 */

import React, { useCallback, useState } from 'react'
import { DialogoDenuncia, type AlvoDenuncia } from './DialogoDenuncia'
import { DialogoBloquear, type PessoaParaBloquear } from './DialogoBloquear'

export function useDialogosModeracao({
  alvo,
  pessoa,
  aoBloquear,
}: {
  alvo: AlvoDenuncia | null
  /** Autor do item; sem ele não há "Bloquear". */
  pessoa: PessoaParaBloquear | null
  aoBloquear?: (userUuid: string) => void
}) {
  const [denunciaAberta, setDenunciaAberta] = useState(false)
  const [bloqueioAberto, setBloqueioAberto] = useState(false)
  const [aberturas, setAberturas] = useState(0)

  // O menu do Radix devolve o foco ao gatilho ao fechar; abrir no próximo
  // quadro evita que esse foco feche o diálogo recém-aberto.
  const abrirDenuncia = useCallback(
    () =>
      window.setTimeout(() => {
        setAberturas((n) => n + 1)
        setDenunciaAberta(true)
      }, 0),
    []
  )
  const abrirBloqueio = useCallback(() => window.setTimeout(() => setBloqueioAberto(true), 0), [])

  const dialogos = (
    <>
      <DialogoDenuncia
        key={aberturas}
        aberta={denunciaAberta}
        aoMudar={setDenunciaAberta}
        alvo={alvo}
        aoQuererBloquear={
          pessoa
            ? () => {
                setDenunciaAberta(false)
                abrirBloqueio()
              }
            : undefined
        }
      />
      <DialogoBloquear aberta={bloqueioAberto} aoMudar={setBloqueioAberto} pessoa={pessoa} aoBloquear={aoBloquear} />
    </>
  )

  return { abrirDenuncia, abrirBloqueio, dialogos }
}
