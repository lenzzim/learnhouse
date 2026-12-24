import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')
const BARRA = 'components/Biblia/BarraLeitor.tsx'
const LEITOR = 'components/Biblia/LeitorBiblia.tsx'
const SHELL = 'components/Discipulei/Navegacao/ShellDiscipulei.tsx'

test('o shell cede a barra do app no leitor e publica a altura da faixa', () => {
  const fonte = ler(SHELL)
  assert.match(fonte, /rotaLeitorBiblia\(pathname\)/)
  assert.match(fonte, /!rotaLeitorBiblia\(pathname\)[^\n]*<BarraSuperior|leitorBiblia \? null : \(?\s*<BarraSuperior/)
  assert.match(fonte, /'--topo-faixa': `\$\{topo\}px`/)
})

test('a barra do leitor fica abaixo da faixa e entra no modo imersivo', () => {
  const fonte = ler(BARRA)
  assert.match(fonte, /data-barra-imersiva="superior"/)
  assert.match(fonte, /top: 'var\(--topo-faixa, 0px\)'/)
  assert.match(fonte, /env\(safe-area-inset-top, 0px\)/)
})

test('Entrar só quando a sessão diz que é visitante (nada enquanto carrega)', () => {
  const fonte = ler(BARRA)
  assert.match(fonte, /status === 'unauthenticated' \? \(/)
  assert.doesNotMatch(fonte, /status === 'loading'|status !== 'authenticated'/)
})

test('o gatilho "livro e capítulo" é só do computador e abre o seletor', () => {
  const fonte = ler(BARRA)
  const gatilho = fonte.match(/<button[^<]*biblia\.livro_capitulo[\s\S]*?<\/button>/)?.[0] ?? ''
  assert.ok(gatilho, 'gatilho não encontrado')
  assert.match(gatilho, /hidden [^"']*lg:inline-flex/)
  assert.match(gatilho, /aria-haspopup="dialog"/)
  assert.match(gatilho, /aria-expanded=\{capituloAberto\}/)
  assert.match(gatilho, /aoMudarCapituloAberto\(true\)/)
  assert.match(fonte, /<SeletorCapitulo/)
})

test('o ⋯ traz comparar, original, destaques e outras traduções, nessa ordem', () => {
  const fonte = ler(BARRA)
  const posicoes = ['<SeletorVersao\n        rotulo={t(\'biblia.comparar_com\')}', "t('biblia.mostrar_original')", "t('biblia.meus_destaques')", '<OutrasTraducoes'].map(
    (trecho) => fonte.indexOf(trecho),
  )
  assert.ok(posicoes.every((p) => p >= 0), String(posicoes))
  assert.deepEqual(posicoes, [...posicoes].sort((a, b) => a - b))
  assert.match(fonte, /aria-pressed=\{mostrarOriginal\}/)
  assert.match(fonte, /useFecharFolha\(\)/)
})

test('o cabeçalho do leitor ficou só com o título oculto e as dicas', () => {
  const fonte = ler(LEITOR)
  const cabecalho = fonte.slice(fonte.indexOf('<header'), fonte.indexOf('</header>'))
  assert.ok(cabecalho)
  assert.match(cabecalho, /<h1 className="sr-only">/)
  assert.doesNotMatch(cabecalho, /<CampoBuscaBiblia|<Seletor|<OutrasTraducoes|meus_destaques/)
  assert.doesNotMatch(fonte, /t\('biblia\.mostrar_original'\)/)
  assert.match(fonte, /<BarraLeitor/)
  assert.match(fonte, /const \[capituloAberto, setCapituloAberto\] = useState\(false\)/)
})

test('sem cor de destaque e sem lados físicos (RTL)', () => {
  assert.doesNotMatch(ler(BARRA), /amber|yellow|gradient|ml-|mr-|pl-|pr-|left-|right-/)
})

test('chaves novas nos quatro idiomas, com árabe em árabe', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { biblia } = JSON.parse(ler(`locales/${idioma}.json`))
    for (const chave of ['livro_capitulo', 'mais_opcoes', 'versao', 'comparar_com']) {
      assert.ok(biblia[chave], `${idioma}.${chave}`)
      if (idioma === 'ar') assert.match(biblia[chave], /[؀-ۿ]/, chave)
    }
  }
})

test('fechar "Meus destaques" devolve o foco ao ⋯', () => {
  assert.match(ler(BARRA), /data-gatilho-menu=""/)
  assert.match(ler(LEITOR), /aoFecharFoco=\{[\s\S]*?\[data-gatilho-menu\]/)
  assert.match(ler('components/Discipulei/Navegacao/FolhaInferior.tsx'), /onCloseAutoFocus=\{aoFecharFoco\}/)
})
