import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('barra de seleção: nome curto à vista, nome completo para o leitor de tela', () => {
  const barra = ler('components/Biblia/BarraVersiculos.tsx')
  assert.match(barra, /<span className="truncate">\{p\.rotuloCurto\}<\/span>/)
  assert.doesNotMatch(barra, /<span className="truncate">\{p\.rotulo\}<\/span>/)
  assert.match(barra, /<p className="sr-only" aria-live="polite">\s*\{p\.rotulo\} —/)
  assert.match(barra, /t\('biblia\.acoes_selecao', \{ ref: p\.rotulo \}\)/)
})

test('o leitor monta o rótulo curto abreviado, com os nomes da versão', () => {
  const leitor = ler('components/Biblia/LeitorBiblia.tsx')
  assert.match(leitor, /rotuloSelecao\(livroInfo\.id, atual\.capitulo, selecao, nomes, true\)/)
  assert.match(leitor, /rotuloCurto=\{rotuloCurtoSel\}/)
})

// Barra dupla (docs/superpowers/plans/2026-12-24-barra-dupla.md, Task 1)
const barraFonte = () => ler('components/Biblia/BarraVersiculos.tsx')
const trecho = (fonte, de, ate) => fonte.slice(fonte.indexOf(de), fonte.indexOf(ate, fonte.indexOf(de)))

test('celular sem menu mais', () => {
  const barra = barraFonte()
  assert.doesNotMatch(barra, /DotsThree/)
  assert.doesNotMatch(barra, /'mais'/)
})

test('cores a um toque', () => {
  const barra = barraFonte()
  assert.match(barra, /aria-label=\{t\('biblia\.grupo_marcar'\)\}/)
  assert.match(barra, /aria-pressed=\{p\.corAtual === cor\}/)
  assert.doesNotMatch(barra, /alternar\('cores'\)/)
})

test('estudar na ordem', () => {
  const barra = barraFonte()
  const ini = barra.indexOf("t('biblia.grupo_estudar')")
  assert.ok(ini > 0)
  const depois = barra.slice(ini)
  const ordem = ["alternar('anotar')", 'p.aoCopiar', 'p.aoComparar', 'p.aoOriginal', 'p.aoCompartilhar'].map((s) => depois.indexOf(s))
  assert.ok(ordem.every((i) => i >= 0), `faltou ação: ${ordem}`)
  assert.deepEqual([...ordem].sort((a, b) => a - b), ordem)
})

test('estudar: rotulo curto com nome inteiro acessivel', () => {
  const barra = barraFonte()
  const estudar = barra.slice(barra.indexOf("t('biblia.grupo_estudar')"))
  assert.match(barra, /const ROTULO_ESTUDO = '[^']*truncate[^']*text-\[0\.7rem\]/)
  assert.equal(estudar.split('className={ROTULO_ESTUDO}').length - 1, 5)
  for (const nome of ['anotar', 'copiar', 'comparar', 'original', 'compartilhar']) {
    assert.match(estudar, new RegExp(`aria-label=\\{t\\('biblia\\.${nome}'\\)\\}`), nome)
  }
})

test('sem sessao: entrar no lugar das cores', () => {
  const marcar = trecho(barraFonte(), "t('biblia.grupo_marcar')", "t('biblia.grupo_estudar')")
  assert.match(marcar, /href=\{p\.hrefEntrar\}/)
  assert.match(marcar, /t\('biblia\.entrar_para_destacar'\)/)
})

test('a pilula continua', () => {
  const barra = barraFonte()
  assert.match(barra, /onClick=\{reabrir\}/)
  assert.match(barra, /t\('biblia\.abrir_acoes'\)/)
})

test('computador sem mudanca', () => {
  const barra = barraFonte()
  assert.match(barra, /SO_COMPUTADOR/)
  for (const acao of ['p.aoCompartilhar', 'p.aoComparar', 'p.aoOriginal', 'p.aoCopiar']) {
    assert.ok(barra.split(acao).length - 1 >= 2, `${acao} deve existir no celular e no computador`)
  }
})

test('marcada para a rolagem', () => {
  assert.match(barraFonte(), /data-barra-selecao/)
})

test('chaves nos quatro idiomas', () => {
  const esperado = {
    pt: ['Marcar', 'Estudar'],
    en: ['Mark', 'Study'],
    es: ['Marcar', 'Estudiar'],
    ar: ['تمييز', 'دراسة'],
  }
  for (const [lingua, [marcar, estudar]] of Object.entries(esperado)) {
    const biblia = JSON.parse(ler(`locales/${lingua}.json`)).biblia
    assert.equal(biblia.grupo_marcar, marcar, lingua)
    assert.equal(biblia.grupo_estudar, estudar, lingua)
  }
})

test('o leitor rola para o versiculo tocado', () => {
  const leitor = ler('components/Biblia/LeitorBiblia.tsx')
  assert.match(leitor, /rolagemParaMostrar\(/)
  assert.match(leitor, /\[data-barra-selecao\]/)
  assert.match(leitor, /max-width: 1023\.98px/)
  assert.match(leitor, /prefers-reduced-motion: reduce/)
})

test('celular: compartilhar com rótulo curto, nome inteiro acessível', () => {
  const celular = trecho(barraFonte(), "{/* celular", "{/* computador")
  assert.match(celular, /<span className=\{ROTULO_ESTUDO\}>\{t\('biblia\.compartilhar_curto'\)\}<\/span>/)
  assert.match(celular, /aria-label=\{t\('biblia\.compartilhar'\)\}/)
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const j = JSON.parse(ler(`locales/${idioma}.json`))
    assert.ok(j.biblia.compartilhar_curto, `${idioma}: compartilhar_curto`)
    assert.ok(j.biblia.compartilhar_curto.length <= 9, `${idioma}: curto`)
  }
})

test('reabrir pela pílula foca o primeiro controle de marcar, não o fechar', () => {
  const reabrir = trecho(barraFonte(), 'const reabrir', '\n  }\n')
  assert.match(reabrir, /querySelector<HTMLElement>\('\[role="group"\] :is\(button, a\)'\)/)
})
