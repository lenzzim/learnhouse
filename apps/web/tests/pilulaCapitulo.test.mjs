import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { capituloVizinho } from '../lib/biblia/referencias.ts'
import { _zerarCanto, donoDoCanto, pedirCanto, pilulaCedeAoDono } from '../lib/discipulei/cantoInferior.ts'
import { publicarAlturaPilula } from '../lib/discipulei/alturaPilula.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')
const PILULA = 'components/Biblia/PilulaCapitulo.tsx'
const LEITOR = 'components/Biblia/LeitorBiblia.tsx'

test('as pontas da Bíblia não têm capítulo vizinho', () => {
  assert.equal(capituloVizinho('GEN', 1, -1), null)
  assert.equal(capituloVizinho('REV', 22, 1), null)
})

test('na ponta, a seta fica desativada em vez de virar link', () => {
  const fonte = ler(PILULA)
  assert.match(fonte, /if \(!href\)[\s\S]*?aria-disabled="true"[\s\S]*?<Link/)
  assert.match(fonte, /href=\{hrefAnterior\}/)
  assert.match(fonte, /href=\{hrefProximo\}/)
})

test('pílula só no celular, acima das abas, com alvos de 44px e setas espelháveis', () => {
  const fonte = ler(PILULA)
  assert.match(fonte, /lg:hidden/)
  assert.match(fonte, /rounded-full/)
  assert.match(fonte, /bottom: 'calc\(var\(--altura-barra-inferior, 0px\) \+ 1rem\)'/)
  assert.match(fonte, /rtl:-scale-x-100/)
  assert.match(fonte, /size-11/)
  assert.match(fonte, /min-h-11/)
  assert.match(fonte, /inert=\{oculta\}/)
  assert.doesNotMatch(fonte, /amber|yellow|gradient|ml-|mr-|pl-|pr-|left-|right-/)
})

test('o nome abre o seletor, focando a pílula antes (Safari)', () => {
  const fonte = ler(PILULA)
  assert.match(fonte, /e\.currentTarget\.focus\([^)]*\)\s*\n\s*aoAbrir\(\)/)
  assert.match(fonte, /aria-label=\{`\$\{t\('biblia\.livro_capitulo'\)\}: \$\{rotulo\}`\}/)
  assert.match(fonte, /aria-haspopup="dialog"/)
})

test('o leitor troca os botões redondos pela pílula, que abre o mesmo seletor', () => {
  const fonte = ler(LEITOR)
  assert.doesNotMatch(fonte, /h-11 w-11 items-center justify-center rounded-full/)
  const uso = fonte.match(/<PilulaCapitulo[\s\S]*?\/>/)?.[0] ?? ''
  assert.match(uso, /aoAbrir=\{\(\) => setCapituloAberto\(true\)\}/)
  assert.match(uso, /oculta=\{escondeFlutuantes\}/)
  assert.match(uso, /hrefAnterior=\{anterior \? montarHref\(anterior\) : null\}/)
  assert.match(uso, /hrefProximo=\{proximo \? montarHref\(proximo\) : null\}/)
})

test('o texto começa com o nome do livro e o número grande, fora do leitor de tela', () => {
  const fonte = ler(LEITOR)
  const cabecalho = fonte.slice(fonte.indexOf('<header'), fonte.indexOf('</header>'))
  assert.match(cabecalho, /<h1 className="sr-only">/)
  const visual = cabecalho.match(/<div aria-hidden="true"[\s\S]*?<\/div>/)?.[0] ?? ''
  assert.match(visual, /nomeLivro\(livroInfo\)/)
  assert.match(visual, /--text-2/)
  assert.match(visual, /atual\.capitulo/)
  assert.match(visual, /--text-3/)
  assert.match(visual, /style=\{SERIF\}/)
})

test('o capítulo carregado entra nos recentes, uma vez por capítulo', () => {
  const fonte = ler(LEITOR)
  // só depois que o texto desse capítulo chegou (o estado anterior ainda diz "pronto" no 1º render)
  assert.match(fonte, /prontoA\?\.id === livroInfo\.id && prontoA\.capitulo === atual\.capitulo/)
  assert.match(
    fonte,
    /try \{[\s\S]{0,400}?adicionarRecente\(lerRecentes\(window\.localStorage\.getItem\(CHAVE_RECENTES\)\)[\s\S]{0,200}?\} catch[\s\S]{0,300}?\}, \[carregado\]\)/,
  )
})

test('rótulos de capítulo anterior e próximo em árabe', () => {
  const { biblia } = JSON.parse(ler('locales/ar.json'))
  for (const chave of ['anterior', 'proximo']) assert.match(biblia[chave], /[؀-ۿ]/, chave)
})

test('o nome do livro no cabeçalho isola a direção ("1 Coríntios" em árabe)', () => {
  assert.match(ler(LEITOR), /<bdi>\{nomeLivro\(livroInfo\)\}<\/bdi>/)
})

test('a pílula só cede o canto aos painéis da própria pessoa, não aos convites', () => {
  _zerarCanto()
  assert.equal(pilulaCedeAoDono(donoDoCanto()), false)
  for (const convite of ['whatsapp', 'instalar', 'estudo']) {
    _zerarCanto()
    pedirCanto(convite)
    assert.equal(pilulaCedeAoDono(donoDoCanto()), false, convite)
  }
  // O painel da pessoa toma o canto do convite, e aí a pílula cede.
  for (const painel of ['selecao', 'verbete']) {
    _zerarCanto()
    pedirCanto('instalar')
    pedirCanto(painel)
    assert.equal(pilulaCedeAoDono(donoDoCanto()), true, painel)
  }
  _zerarCanto()
  const fonte = ler(LEITOR)
  assert.match(fonte, /const donoCanto = useDonoDoCanto\(\)/)
  assert.match(fonte, /escondeFlutuantes = interfaceOculta \|\| pilulaCedeAoDono\(donoCanto\) \|\| selecao\.length > 0/)
})

test('a pílula publica a altura que ocupa e a retira quando some', () => {
  const vars = new Map()
  const raiz = { style: { setProperty: (k, v) => vars.set(k, v), removeProperty: (k) => vars.delete(k) } }
  publicarAlturaPilula(raiz, 50)
  assert.equal(vars.get('--altura-pilula'), '62px')
  publicarAlturaPilula(raiz, 0) // display:none no computador, ou oculta
  assert.equal(vars.has('--altura-pilula'), false)
  const fonte = ler(PILULA)
  assert.match(fonte, /new ResizeObserver/)
  assert.match(fonte, /if \(oculta\) return/)
  // a limpeza do efeito (desmontar ou ocultar) zera a variável
  assert.match(fonte, /observador\.disconnect\(\)\s*\n\s*publicarAlturaPilula\(raiz, 0\)/)
})

test('os convites do canto sobem a altura da pílula (zero fora do leitor)', () => {
  for (const caminho of [
    'components/Discipulei/ConviteInstalar.tsx',
    'components/Discipulei/ConvitesEstudoGlobais.tsx',
  ]) {
    assert.match(ler(caminho), /bottom:.*var\(--altura-pilula, 0px\)/, caminho)
  }
})

test('o nome na pílula diz se o seletor está aberto', () => {
  assert.match(ler(PILULA), /aria-haspopup="dialog"\s*\n\s*aria-expanded=\{aberto\}/)
  assert.match(ler(LEITOR).match(/<PilulaCapitulo[\s\S]*?\/>/)?.[0] ?? '', /aberto=\{capituloAberto\}/)
})
