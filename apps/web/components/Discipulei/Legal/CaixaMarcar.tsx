'use client'

/**
 * Caixa de aceite P&B. Continua um checkbox nativo (teclado, leitor de tela,
 * Formik); só o desenho muda. A cor vem do texto em volta (`currentColor`) e o
 * visto usa a cor da página, que contrasta nos temas escuro e claro.
 *
 * Os `!` são necessários: discipulei-dark.css fica fora de @layer e o
 * `.dark input` de lá ganharia das utilitárias (fundo, cor e borda).
 */

import React from 'react'
import { Check } from '@phosphor-icons/react'
import { FOCO } from '@components/Discipulei/Navegacao/estilos'

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'>

const CaixaMarcar = React.forwardRef<HTMLInputElement, Props>(function CaixaMarcar(
  { className = '', ...props },
  ref,
) {
  return (
    <span className="relative inline-flex h-5 w-5 shrink-0">
      <input
        {...props}
        ref={ref}
        type="checkbox"
        className={`peer m-0 h-5 w-5 cursor-pointer appearance-none rounded-[6px] border-2 border-current! bg-transparent! text-inherit! checked:bg-current! disabled:cursor-not-allowed disabled:opacity-40 ${FOCO} focus-visible:outline-solid ${className}`}
      />
      <Check
        size={14}
        weight="bold"
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 m-auto hidden text-[var(--page)] peer-checked:block peer-disabled:opacity-40"
      />
    </span>
  )
})

export default CaixaMarcar
