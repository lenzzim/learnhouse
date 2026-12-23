// node --test lib/discipulei/entrada.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  destinoLogin,
  fonteOg,
  lerVitrine,
  situacaoSessao,
  proximaAcaoRenovacao,
  MAX_TENTATIVAS_RENOVACAO,
  LIMITE_RENOVACAO_MS,
  resultadoCompartilhado,
  cabecalhosDoVisitante,
  tituloDaAba,
} from './entrada.ts'

const resposta = (status, corpo) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => {
    if (corpo instanceof Error) throw corpo
    return corpo
  },
})

const AREA = {
  community_uuid: 'community_a',
  name: 'Área A',
  secao: 'comunidade',
  ordem: 1,
  frase: 'Uma frase.',
  icone: 'sun',
  cor: 'ceu',
  thumbnail_image: null,
}

test('lerVitrine: 200 devolve as áreas só com os campos da vitrine', async () => {
  const areas = await lerVitrine(resposta(200, [{ ...AREA, description: 'longa', posts: 3 }]))
  assert.deepEqual(areas, [AREA])
})

test('lerVitrine: 403 (plano abaixo do Standard), erro ou corpo estranho viram lista vazia', async () => {
  assert.deepEqual(await lerVitrine(resposta(403, { detail: 'plan' })), [])
  assert.deepEqual(await lerVitrine(resposta(429, null)), [])
  assert.deepEqual(await lerVitrine(resposta(500, null)), [])
  assert.deepEqual(await lerVitrine(resposta(200, { nao: 'lista' })), [])
  assert.deepEqual(await lerVitrine(resposta(200, new Error('json quebrado'))), [])
  assert.deepEqual(await lerVitrine(resposta(200, [{ name: 'sem uuid' }, null, 'x'])), [])
  assert.deepEqual(await lerVitrine(null), [])
})

test('destinoLogin leva ao login com a volta (next) para a rota pedida', () => {
  assert.equal(destinoLogin('/community/x'), '/login?next=%2Fcommunity%2Fx')
  assert.equal(
    destinoLogin('/community/x/discussion/y'),
    '/login?next=%2Fcommunity%2Fx%2Fdiscussion%2Fy'
  )
  assert.equal(destinoLogin('/agenda'), '/login?next=%2Fagenda')
})

test('destinoLogin nunca volta para fora do site: cai em /', () => {
  for (const ruim of [
    'https://evil',
    '//evil',
    '/\\evil',
    '\\\\evil',
    'javascript:alert(1)',
    '/\tevil',
    '',
    null,
    undefined,
  ]) {
    assert.equal(destinoLogin(ruim), '/login?next=%2F', `entrada: ${JSON.stringify(ruim)}`)
  }
})

test('fonteOg: discussão usa o compartilhado e espaço usa a vitrine', () => {
  assert.equal(fonteOg('discussao'), 'compartilhado')
  assert.equal(fonteOg('espaco'), 'vitrine')
})

test('fonteOg: o resto nunca busca conteúdo', () => {
  assert.equal(fonteOg('comunidades'), 'fixa')
  for (const t of [null, undefined, '', 'generico', 'outro']) {
    assert.equal(fonteOg(t), 'generica')
  }
})

test('situacaoSessao: sem sessão nenhuma é visitante (vai ao login)', () => {
  assert.equal(situacaoSessao(null), 'visitante')
  assert.equal(situacaoSessao(undefined), 'visitante')
})

test('situacaoSessao: cookie de refresh sem access token é membro renovando (nunca login nem 404)', () => {
  assert.equal(situacaoSessao({ user: undefined, roles: [], tokens: undefined, unresolved: true }), 'renovando')
  assert.equal(situacaoSessao({ user: {}, tokens: {} }), 'renovando')
})

test('situacaoSessao: access token válido é membro logado', () => {
  assert.equal(situacaoSessao({ user: { id: 1 }, tokens: { access_token: 'tok' } }), 'logado')
})

// RenovarSessao: decisão do próximo passo (fix round 1).
const base = {
  status: 'authenticated',
  tentativas: 0,
  emAndamento: false,
  aguardandoRecarga: false,
  tokenNovo: null,
  recarregadoCom: null,
  decorridoMs: 0,
}

test('proximaAcaoRenovacao: autenticado na montagem com servidor velho -> renova, depois recarrega uma vez', () => {
  assert.equal(proximaAcaoRenovacao(base), 'renovar')
  assert.equal(proximaAcaoRenovacao({ ...base, tentativas: 1, emAndamento: true }), 'esperar')
  assert.equal(proximaAcaoRenovacao({ ...base, tentativas: 1, tokenNovo: 't1' }), 'recarregar')
  // Recarregou com t1 e a página continua aqui: não recarrega de novo com o mesmo token.
  assert.equal(proximaAcaoRenovacao({ ...base, tentativas: 1, tokenNovo: 't1', recarregadoCom: 't1', aguardandoRecarga: true }), 'esperar')
  assert.notEqual(proximaAcaoRenovacao({ ...base, tentativas: 1, tokenNovo: 't1', recarregadoCom: 't1' }), 'recarregar')
})

test('proximaAcaoRenovacao: token renovado -> recarrega a rota', () => {
  assert.equal(proximaAcaoRenovacao({ ...base, status: 'unauthenticated', tentativas: 1, tokenNovo: 'novo' }), 'recarregar')
})

test('proximaAcaoRenovacao: sem progresso, depois do limite mostra Entrar', () => {
  const semProgresso = { ...base, status: 'unauthenticated', tentativas: MAX_TENTATIVAS_RENOVACAO }
  assert.equal(proximaAcaoRenovacao(semProgresso), 'entrar')
  assert.equal(proximaAcaoRenovacao({ ...base, status: 'unauthenticated', decorridoMs: LIMITE_RENOVACAO_MS }), 'entrar')
  // Mesmo com algo em andamento, o tempo-limite vence.
  assert.equal(proximaAcaoRenovacao({ ...base, emAndamento: true, decorridoMs: LIMITE_RENOVACAO_MS + 1 }), 'entrar')
})

test('proximaAcaoRenovacao: o mesmo estado repetido nunca vira laço', () => {
  const parado = { ...base, tentativas: MAX_TENTATIVAS_RENOVACAO, tokenNovo: 't', recarregadoCom: 't' }
  for (let i = 0; i < 5; i++) assert.equal(proximaAcaoRenovacao(parado), 'entrar')
  // Enquanto o AuthContext ainda carrega, espera (não dispara renovação em paralelo).
  assert.equal(proximaAcaoRenovacao({ ...base, status: 'loading' }), 'esperar')
})

test('resultadoCompartilhado: limite e falha da API pedem nova tentativa, não 404', () => {
  assert.equal(resultadoCompartilhado(200), 'ok')
  assert.equal(resultadoCompartilhado(429), 'tente_de_novo')
  assert.equal(resultadoCompartilhado(500), 'tente_de_novo')
  assert.equal(resultadoCompartilhado(503), 'tente_de_novo')
  // Sem resposta (API fora, rede): também nova tentativa.
  assert.equal(resultadoCompartilhado(null), 'tente_de_novo')
  // O que a API nega continua "não encontrado".
  assert.equal(resultadoCompartilhado(404), 'nao_encontrado')
  assert.equal(resultadoCompartilhado(403), 'nao_encontrado')
  assert.equal(resultadoCompartilhado(400), 'nao_encontrado')
  assert.equal(resultadoCompartilhado(422), 'nao_encontrado')
})

test('cabecalhosDoVisitante: repassa só X-Forwarded-For e X-Real-IP, como recebidos', () => {
  const recebidos = new Map([
    ['x-forwarded-for', '192.0.2.10, 10.0.0.1'],
    ['x-real-ip', '192.0.2.10'],
    ['cookie', 'sessao=segredo'],
    ['authorization', 'Bearer x'],
  ])
  assert.deepEqual(cabecalhosDoVisitante((n) => recebidos.get(n) ?? null), {
    'X-Forwarded-For': '192.0.2.10, 10.0.0.1',
    'X-Real-IP': '192.0.2.10',
  })
  assert.deepEqual(cabecalhosDoVisitante(() => null), {})
  assert.deepEqual(cabecalhosDoVisitante((n) => (n === 'x-real-ip' ? '  ' : null)), {})
})

test('tituloDaAba: só o membro logado busca o nome; visitante e renovando nem chamam a API', async () => {
  let chamadas = 0
  const buscar = async () => {
    chamadas++
    return 'Área A'
  }
  const formatar = (n) => `${n} — Org`
  assert.equal(await tituloDaAba('visitante', buscar, 'Comunidade — Org', formatar), 'Comunidade — Org')
  assert.equal(await tituloDaAba('renovando', buscar, 'Comunidade — Org', formatar), 'Comunidade — Org')
  assert.equal(chamadas, 0)
  assert.equal(await tituloDaAba('logado', buscar, 'Comunidade — Org', formatar), 'Área A — Org')
  assert.equal(chamadas, 1)
})

test('tituloDaAba: sem nome ou com erro, fica o genérico', async () => {
  const formatar = (n) => `${n} — Org`
  assert.equal(await tituloDaAba('logado', async () => null, 'G', formatar), 'G')
  assert.equal(await tituloDaAba('logado', async () => '   ', 'G', formatar), 'G')
  assert.equal(await tituloDaAba('logado', async () => { throw new Error('403') }, 'G', formatar), 'G')
})
