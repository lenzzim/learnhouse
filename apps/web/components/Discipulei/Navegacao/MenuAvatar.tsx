'use client'

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import {
  ArrowUpRight,
  BellSimple,
  BookmarkSimple,
  CalendarBlank,
  CalendarCheck,
  CaretUpDown,
  ClockCountdown,
  Flag,
  Globe,
  GraduationCap,
  Robot,
  ShieldCheck,
  SignOut,
  SquaresFour,
  UserCircle,
  UsersThree,
  WhatsappLogo,
} from '@phosphor-icons/react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@components/ui/dropdown-menu'
import UserAvatar from '@components/Objects/UserAvatar'
import { signOut } from '@components/Contexts/AuthContext'
import { ROTA_APRENDER, urlAgendar } from '@/lib/discipulei/nav'
import { avisarAgendamento } from '@/lib/discipulei/convitesEstudo'
import { IDIOMAS_SELETOR, escolherIdioma } from '@components/Utils/LanguageSwitcher'
import { useDadosNav } from './useDadosNav'
import { useIdiomaDiscipulei } from '../useIdioma'
import { FOCO } from './estilos'
import { ROTA_NOTIFICACOES, ROTA_PESSOAS, useNaoLidas } from '../Social/comum'
import { abrirPassoWhatsapp, useMeuWhatsapp } from '../WhatsApp/comum'
import { ROTA_MODERACAO, useModeracaoNav } from '../Moderacao/useModeracaoNav'
import { mailtoDenuncia, useContatoModeracao } from '../Moderacao/ContatoModeracao'
import { useAssistentesLigados } from '../Assistentes/useAssistentesLigados'

/** Rotas da v5: salvos (N44) e Agenda (antes bate-papos, N45). */
const ROTA_SALVOS = '/salvos'
const ROTA_PROGRAMADOS = '/programados'
const ROTA_ASSISTENTES = '/assistentes'
const ROTA_BATEPAPOS = '/agenda'

const ITEM =
  'flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-3 text-sm text-[var(--text)] ' +
  'focus:bg-[var(--surface)] data-[highlighted]:bg-[var(--surface)] outline-none'

/**
 * Menu do avatar: Perfil/Conta, Aprender (só no celular; no computador está
 * na barra lateral), Agendar estudo (site), Painel admin (só admin), Idioma
 * (PT/EN/ES) e Sair. `variante="completa"` é a linha do rodapé da barra lateral;
 * `compacta` é só o avatar, na barra superior do celular.
 */
export function MenuAvatar({ variante }: { variante: 'completa' | 'compacta' }) {
  const { t } = useTranslation()
  const idioma = useIdiomaDiscipulei()
  const { usuario, ehAdmin, orgId } = useDadosNav()
  const assistentesLigados = useAssistentesLigados()
  const naoLidas = useNaoLidas()
  const whatsapp = useMeuWhatsapp()
  // Moderação (admins e Equipe) e o contato publicado para denúncias.
  const moderacao = useModeracaoNav()
  const emailDenuncia = useContatoModeracao(orgId)
  // Ponto discreto no avatar quando há menção nova (N39).
  const ponto = naoLidas > 0 && (
    <span
      aria-hidden="true"
      className="absolute end-1 top-1 h-2.5 w-2.5 rounded-full border-2 border-[var(--page)] bg-[var(--text)]"
    />
  )
  const rotuloMenu = naoLidas > 0 ? `${t('nav.menu_conta')} (${t('social.notificacoes.nao_lidas', { count: naoLidas })})` : t('nav.menu_conta')

  const nome =
    `${usuario?.first_name || ''} ${usuario?.last_name || ''}`.trim() || usuario?.username || ''

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        {variante === 'compacta' ? (
          <button
            type="button"
            aria-label={rotuloMenu}
            className={`relative inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-[var(--surface)] ${FOCO}`}
          >
            <UserAvatar width={30} rounded="rounded-full" shadow="shadow-none" borderColor="border-transparent" />
            {ponto}
          </button>
        ) : (
          <button
            type="button"
            aria-label={rotuloMenu}
            className={`relative flex min-h-12 w-full items-center gap-3 rounded-lg px-2 text-start hover:bg-[var(--surface)] ${FOCO}`}
          >
            <span className="relative inline-flex">
              <UserAvatar width={32} rounded="rounded-full" shadow="shadow-none" borderColor="border-transparent" />
              {naoLidas > 0 && (
                <span aria-hidden="true" className="absolute -end-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-[var(--page)] bg-[var(--text)]" />
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-[var(--text)]">{nome}</span>
            </span>
            <CaretUpDown size={16} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
          </button>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align={variante === 'compacta' ? 'end' : 'start'}
        side={variante === 'compacta' ? 'bottom' : 'top'}
        sideOffset={8}
        className="w-64 rounded-xl border border-[var(--line-strong)] bg-[var(--panel)] p-1.5 text-[var(--text)]"
        style={{ zIndex: 'var(--z-dropdown)' as any, boxShadow: 'var(--sombra-md)' }}
      >
        <DropdownMenuLabel className="px-3 py-2">
          <span className="block truncate text-sm font-semibold text-[var(--text)]">{nome}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator className="my-1 bg-[var(--line)]" />
        <DropdownMenuItem asChild className={ITEM}>
          <Link href="/account/general">
            <UserCircle size={18} aria-hidden="true" />
            {t('nav.perfil_conta')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild className={ITEM}>
          <Link href={ROTA_NOTIFICACOES}>
            <BellSimple size={18} aria-hidden="true" />
            <span className="flex-1">{t('social.notificacoes.titulo')}</span>
            {naoLidas > 0 && (
              <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--text)] px-1.5 text-xs font-semibold text-[var(--page)]">
                {naoLidas}
              </span>
            )}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild className={ITEM}>
          <Link href={ROTA_PESSOAS}>
            <UsersThree size={18} aria-hidden="true" />
            {t('social.pessoas.titulo')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild className={ITEM}>
          <Link href={ROTA_SALVOS}>
            <BookmarkSimple size={18} aria-hidden="true" />
            {t('salvos.titulo')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild className={ITEM}>
          <Link href={ROTA_PROGRAMADOS}>
            <ClockCountdown size={18} aria-hidden="true" />
            {t('programados.lista.titulo')}
          </Link>
        </DropdownMenuItem>
        {assistentesLigados && (
          <DropdownMenuItem asChild className={ITEM}>
            <Link href={ROTA_ASSISTENTES}>
              <Robot size={18} aria-hidden="true" />
              {t('assistentes.titulo')}
            </Link>
          </DropdownMenuItem>
        )}
        <DropdownMenuItem asChild className={ITEM}>
          <Link href={ROTA_BATEPAPOS}>
            <CalendarBlank size={18} aria-hidden="true" />
            {t('agenda.nav')}
          </Link>
        </DropdownMenuItem>
        {whatsapp.habilitado &&
          (whatsapp.dados?.url ? (
            <DropdownMenuItem asChild className={ITEM}>
              <a href={whatsapp.dados.url} target="_blank" rel="noopener noreferrer">
                <WhatsappLogo size={18} aria-hidden="true" />
                <span className="flex-1">{t('whatsapp.cartao_titulo')}</span>
                <ArrowUpRight size={14} aria-hidden="true" className="text-[var(--text-3)] rtl:-scale-x-100" />
                <span className="sr-only">({t('whatsapp.nova_aba')})</span>
              </a>
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem className={ITEM} onSelect={() => abrirPassoWhatsapp()}>
              <WhatsappLogo size={18} aria-hidden="true" />
              {t('whatsapp.cartao_titulo')}
            </DropdownMenuItem>
          ))}
        {variante === 'compacta' && (
          <DropdownMenuItem asChild className={ITEM}>
            <Link href={ROTA_APRENDER}>
              <GraduationCap size={18} aria-hidden="true" />
              {t('nav.aprender')}
            </Link>
          </DropdownMenuItem>
        )}
        <DropdownMenuItem asChild className={ITEM}>
          <a href={urlAgendar('menu', 'agendar', idioma)} target="_blank" rel="noopener" onClick={avisarAgendamento}>
            <CalendarCheck size={18} aria-hidden="true" />
            <span className="flex-1">{t('nav.agendar_estudo')}</span>
            <ArrowUpRight size={14} aria-hidden="true" className="text-[var(--text-3)] rtl:-scale-x-100" />
            <span className="sr-only">({t('chamada_estudo.nova_aba')})</span>
          </a>
        </DropdownMenuItem>
        {ehAdmin && (
          <DropdownMenuItem asChild className={ITEM}>
            <Link href="/dash">
              <SquaresFour size={18} aria-hidden="true" />
              {t('nav.painel_admin')}
            </Link>
          </DropdownMenuItem>
        )}
        {moderacao.podeModerar && (
          <DropdownMenuItem asChild className={ITEM}>
            <Link href={ROTA_MODERACAO}>
              <ShieldCheck size={18} aria-hidden="true" />
              <span className="flex-1">{t('moderacao.nav')}</span>
              {moderacao.pendentes > 0 && (
                <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--text)] px-1.5 text-xs font-semibold text-[var(--page)]">
                  {moderacao.pendentes}
                </span>
              )}
            </Link>
          </DropdownMenuItem>
        )}
        {emailDenuncia && (
          <DropdownMenuItem asChild className={ITEM}>
            <a href={mailtoDenuncia(emailDenuncia, t('moderacao.contato.assunto'))}>
              <Flag size={18} aria-hidden="true" />
              {t('moderacao.contato.link')}
            </a>
          </DropdownMenuItem>
        )}
        <DropdownMenuSeparator className="my-1 bg-[var(--line)]" />
        <DropdownMenuLabel className="flex items-center gap-2 px-3 pb-1 pt-1.5 text-xs font-medium text-[var(--text-3)]">
          <Globe size={14} aria-hidden="true" />
          {t('nav.idioma')}
        </DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={idioma}
          onValueChange={(code) => {
            escolherIdioma(code)
          }}
          className="flex gap-1 px-1.5 pb-1"
        >
          {IDIOMAS_SELETOR.map((l) => (
            <DropdownMenuRadioItem
              key={l.code}
              value={l.code}
              lang={l.code === 'pt' ? 'pt-BR' : l.code}
              // não fecha o menu: a troca aparece na hora, ainda com o menu aberto
              onSelect={(e) => e.preventDefault()}
              className={
                'min-h-11 flex-1 cursor-pointer justify-center rounded-md border border-[var(--line)] px-1 ps-1 text-sm ' +
                'text-[var(--text-2)] outline-none [&>span:first-child]:hidden ' +
                'focus:bg-[var(--surface)] data-[highlighted]:bg-[var(--surface)] ' +
                'data-[state=checked]:border-[var(--line-strong)] data-[state=checked]:bg-[var(--surface)] ' +
                'data-[state=checked]:font-semibold data-[state=checked]:text-[var(--text)]'
              }
            >
              {l.nativeName}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator className="my-1 bg-[var(--line)]" />
        <DropdownMenuItem
          className={ITEM}
          onSelect={() => {
            signOut({ callbackUrl: '/' })
          }}
        >
          <SignOut size={18} aria-hidden="true" data-dir-flip />
          {t('nav.sair')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export default MenuAvatar
