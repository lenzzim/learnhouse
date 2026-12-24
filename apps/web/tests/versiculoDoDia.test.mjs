import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

const CARTAO = 'components/Discipulei/VersiculoDoDia/CartaoVersiculo.tsx'

test('cartao usa useTextoDoTrecho e mostra credito', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /import \{ useTextoDoTrecho \} from '@components\/Biblia\/useTextoDoTrecho'/)
  assert.match(fonte, /useTextoDoTrecho\(/)
  assert.match(fonte, /info\?\.fonte === 'licenciada' \|\| pronto\?\.recuou/)
  assert.match(fonte, /copyrightCurto/)
})

test('query troca no dia e no foco', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /queryKey: \['discipulei', 'versiculo-do-dia', diaBrasilia\(\)\]/)
  assert.match(fonte, /staleTime: 60 \* 60 \* 1000/)
  assert.match(fonte, /refetchOnWindowFocus: true/)
  assert.match(fonte, /retry: 1\b/)
})

test('anotar usa a versao mostrada', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /urlTcdComCitacao\([^\n]*data\.ref, pronto\.versao\)/)
})

test('anotar abre o TCD do dia local, como o cartao da passagem', () => {
  const chamada = ler(CARTAO).match(/urlTcdComCitacao\(.*/g)?.join('\n') ?? ''
  assert.match(chamada, /dataLocal\(\)/)
  assert.doesNotMatch(chamada, /diaBrasilia\(\)/)
})

test('cartao avisa quando cai na versao aberta', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /pronto\?\.recuou && info|pronto\.recuou && info/)
  assert.match(fonte, /t\('passagem\.versao_aberta', \{ versao: info\.nome \}\)/)
})

test('hoje mostra o versiculo antes da passagem', () => {
  const fonte = ler('app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx')
  const versiculo = fonte.indexOf('<CartaoVersiculo className="mt-8" />')
  const passagem = fonte.indexOf('<CartaoPassagem className="mt-8" />')
  assert.ok(versiculo >= 0, 'sem <CartaoVersiculo>')
  assert.ok(versiculo < passagem)
})

test('servico sem token', () => {
  const fonte = ler('services/biblia/versiculoDoDia.ts')
  assert.match(fonte, /biblia\/versiculo-do-dia/)
  assert.match(fonte, /errorHandling\(/)
  assert.doesNotMatch(fonte, /RequestBodyWithAuthHeader|Authorization/)
})

test('chaves nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { versiculo_dia } = JSON.parse(ler(`locales/${idioma}.json`))
    for (const chave of ['titulo', 'ler_capitulo', 'anotar', 'erro_texto']) {
      assert.ok(versiculo_dia?.[chave], `${idioma}: versiculo_dia.${chave}`)
    }
  }
})

test('passagem segue com o hook movido', () => {
  const fonte = ler('components/Discipulei/Passagem/CartaoPassagem.tsx')
  assert.match(fonte, /import \{ useTextoDoTrecho \} from '@components\/Biblia\/useTextoDoTrecho'/)
  assert.doesNotMatch(fonte, /useTextoDaPassagem/)
})

test('esqueleto tem a estrutura e a altura do cartao pronto', () => {
  const fonte = ler(CARTAO)
  assert.doesNotMatch(fonte, /min-h-\[9rem\]/)
  // a mesma reserva do versículo no texto carregando e no texto pronto
  assert.match(fonte, /const VERSO = 'mt-3 min-h-\[7\.3125rem\] sm:min-h-\[3\.65625rem\]'/)
  assert.match(fonte, /<p dir="auto" lang=\{info\?\.idioma\} className=\{`\$\{VERSO\} /)
  assert.match(fonte, /function LinhasDoVerso\([\s\S]{0,200}className=\{`\$\{VERSO\} /)
  assert.equal(fonte.match(/<LinhasDoVerso \/>/g)?.length, 2, 'esqueleto e texto carregando')
  // título, referência e botões na altura real
  assert.match(fonte, /h-\[1\.5625rem\]/)
  assert.match(fonte, /mt-2 h-5 /)
  // 128 + 96 + 8 de vão cabem nos 286 px de um celular de 360
  assert.match(fonte, /\{ botao: 'ler', largura: 'w-32' \}, \{ botao: 'anotar', largura: 'w-24' \}/)
  assert.match(fonte, /className=\{`h-11 \$\{largura\} rounded-full/)
})

test('cada busca redesenha o cartao', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /const \{ data, isError, dataUpdatedAt, errorUpdatedAt \} = useQuery\(/)
})

test('voltar ao app num dia novo redesenha o cartao', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /const diasAgora = \(\) => `\$\{diaBrasilia\(\)\} \$\{dataLocal\(\)\}`/)
  assert.match(fonte, /setDias\(diasAgora\(\)\)/)
  assert.match(fonte, /document\.addEventListener\('visibilitychange', aoVoltar\)/)
  assert.match(fonte, /window\.addEventListener\('focus', aoVoltar\)/)
  assert.match(fonte, /document\.removeEventListener\('visibilitychange', aoVoltar\)/)
  assert.match(fonte, /window\.removeEventListener\('focus', aoVoltar\)/)
})

test('erro na busca nao mostra cartao', () => {
  assert.match(ler(CARTAO), /if \(!data\) \{\s*(\/\/.*\s*)*if \(isError\) return null/)
})

test('ler o capitulo abre o capitulo, nao o trecho', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /const codigoCapitulo = codigoReferencia\(\{ livroId: referencia\.livroId, capitulo: referencia\.capitulo \}\)/)
  assert.match(fonte, /urlLeitor\(codigoCapitulo\)/)
})

test('versao licenciada reserva a linha do credito desde o esqueleto', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /<Esqueleto className=\{className\} licenciada=\{licenciada\} \/>/)
  assert.equal(fonte.match(/<LinhaDoCredito \/>/g)?.length, 2, 'esqueleto e texto carregando')
})
