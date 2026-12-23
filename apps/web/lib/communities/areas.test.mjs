import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { SECOES, ICONES, CORES, ordenarAreas, agruparPorSecao, contrasteComBranco } from './areas.ts'
import { agruparEmSecoes } from './audiencia.ts'

const area = (name, extra = {}) => ({ name, public: true, creation_date: '2026-01-01T00:00:00Z', ...extra })
const pin = (iso) => ({ moderation_settings: { pinned_at: iso } })

test('ordem: fixadas, depois ordem (nulos por último), depois data de criação', () => {
  const lista = [
    area('E', { creation_date: '2026-03-01T00:00:00Z' }),
    area('D', { creation_date: '2026-02-01T00:00:00Z' }),
    area('C', { ordem: 5 }),
    area('B', { ordem: 2 }),
    area('A', { ordem: 9, ...pin('2026-05-01T00:00:00Z') }),
    area('Zero', { ordem: 0 }),
  ]
  assert.deepEqual(ordenarAreas(lista).map((a) => a.name), ['A', 'Zero', 'B', 'C', 'D', 'E'])
  assert.deepEqual(lista.map((a) => a.name), ['E', 'D', 'C', 'B', 'A', 'Zero'], 'não muta a entrada')
})

test('seções na ordem exata e área sem secao cai na seção calculada', () => {
  const lista = [
    area('Desafio', { secao: 'desafios' }),
    area('Homens A', { secao: 'homens_mulheres' }),
    area('Estudo', { secao: 'discipulos' }),
    area('Livre'),
    area('Aberta', { secao: 'comunidade' }),
  ]
  const grupos = agruparPorSecao(lista, () => 'comunidade')
  assert.deepEqual(grupos.map((g) => g.secao), ['comunidade', 'discipulos', 'homens_mulheres', 'desafios'])
  assert.deepEqual(grupos[0].areas.map((a) => a.name), ['Livre', 'Aberta'])
})

test('seção vazia não aparece; seção calculada fora da lista vem depois das fixas', () => {
  const grupos = agruparPorSecao([area('X', { secao: 'desafios' }), area('Y')], () => 'grupo:Equipe')
  assert.deepEqual(grupos.map((g) => g.secao), ['desafios', 'grupo:Equipe'])
  assert.deepEqual(agruparPorSecao([], () => 'comunidade'), [])
})

test('dentro da seção usa a ordem nova', () => {
  const grupos = agruparPorSecao(
    [area('B', { secao: 'comunidade', ordem: 2 }), area('A', { secao: 'comunidade', ordem: 1 })],
    () => 'comunidade'
  )
  assert.deepEqual(grupos[0].areas.map((a) => a.name), ['A', 'B'])
})

test('agruparEmSecoes delega: secao explícita manda, sem secao mantém o cálculo de hoje', () => {
  const lista = [
    area('Estudo', { secao: 'discipulos', audience: { kind: 'group', groups: ['Discípulos'] } }),
    area('Testemunhos', { audience: { kind: 'open', groups: [] } }),
    area('Equipe', { audience: { kind: 'group', groups: ['Equipe'] } }),
  ]
  const secoes = agruparEmSecoes(lista)
  assert.deepEqual(secoes.map((s) => s.chave), ['comunidade', 'discipulos', 'grupo:Equipe'])
  assert.deepEqual(secoes[2].grupos, ['Equipe'])
})

// Paridade com a API: apps/api/src/services/communities/areas.py
const py = readFileSync(new URL('../../../api/src/services/communities/areas.py', import.meta.url), 'utf8')
const tupla = (nome) => {
  const m = py.match(new RegExp(`^${nome}\\s*=\\s*\\(([^)]*)\\)`, 'm'))
  assert.ok(m, `${nome} não encontrado no areas.py`)
  return [...m[1].matchAll(/"([^"]*)"/g)].map((x) => x[1])
}

test('paridade com a API: SECOES, ICONES e chaves de CORES', () => {
  assert.deepEqual([...SECOES], tupla('SECOES'))
  assert.deepEqual([...ICONES], tupla('ICONES'))
  assert.deepEqual(Object.keys(CORES), tupla('CORES'))
})

test('paleta: toda cor tem contraste AA (>= 4.5) com o texto branco da capa', () => {
  for (const [chave, cor] of Object.entries(CORES)) {
    assert.match(cor, /^#[0-9a-f]{6}$/i, chave)
    assert.ok(contrasteComBranco(cor) >= 4.5, `${chave} ${cor} contraste ${contrasteComBranco(cor).toFixed(2)}`)
  }
})
