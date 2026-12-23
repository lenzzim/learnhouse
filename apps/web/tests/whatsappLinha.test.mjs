import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  chaveAbriuWhatsapp,
  estadoLinhaWhatsapp,
  lerAbriuWhatsapp,
  limparAbriuWhatsapp,
  marcarAbriuWhatsapp,
  marcarAbriuEAvisarDepois,
  lerDicaEntrouWhatsapp,
  guardarDicaEntrouWhatsapp,
} from '../lib/discipulei/whatsappLinha.ts'

test('ordem dos estados da linha do WhatsApp', () => {
  const base = { habilitado: true, carregando: false, group: 'homens', joined: false, url: 'x', abriu: false }
  assert.equal(estadoLinhaWhatsapp({ ...base, habilitado: false }), 'oculta')
  assert.equal(estadoLinhaWhatsapp({ ...base, joined: true, abriu: true }), 'oculta')
  assert.equal(estadoLinhaWhatsapp({ ...base, carregando: true }), 'carregando')
  assert.equal(estadoLinhaWhatsapp({ ...base, group: null, url: null }), 'escolher')
  assert.equal(estadoLinhaWhatsapp({ ...base, group: null, url: null, abriu: true }), 'escolher')
  assert.equal(estadoLinhaWhatsapp({ ...base, url: null }), 'em_breve')
  assert.equal(estadoLinhaWhatsapp({ ...base, url: null, abriu: true }), 'em_breve')
  assert.equal(estadoLinhaWhatsapp(base), 'entrar')
  assert.equal(estadoLinhaWhatsapp({ ...base, abriu: true }), 'confirmar')
})

function armazenamentoFalso() {
  const dados = new Map()
  return {
    getItem: (k) => (dados.has(k) ? dados.get(k) : null),
    setItem: (k, v) => void dados.set(k, String(v)),
    removeItem: (k) => void dados.delete(k),
  }
}

test('marca "abriu o link" por org: ida e volta', () => {
  const a = armazenamentoFalso()
  assert.equal(chaveAbriuWhatsapp(7), 'discipulei:whatsapp-abriu:7')
  assert.equal(lerAbriuWhatsapp(7, a), false)
  marcarAbriuWhatsapp(7, a)
  assert.equal(lerAbriuWhatsapp(7, a), true)
  assert.equal(lerAbriuWhatsapp(8, a), false)
  limparAbriuWhatsapp(7, a)
  assert.equal(lerAbriuWhatsapp(7, a), false)
})

test('armazenamento que lança vira "não abriu" e não quebra', () => {
  const quebrado = {
    getItem: () => {
      throw new Error('SecurityError')
    },
    setItem: () => {
      throw new Error('QuotaExceededError')
    },
    removeItem: () => {
      throw new Error('SecurityError')
    },
  }
  assert.equal(lerAbriuWhatsapp(7, quebrado), false)
  assert.doesNotThrow(() => marcarAbriuWhatsapp(7, quebrado))
  assert.doesNotThrow(() => limparAbriuWhatsapp(7, quebrado))
})

test('"Entrar": a marca é gravada já, o aviso só depois do clique (a âncora não some antes de abrir)', () => {
  const a = armazenamentoFalso()
  const agendados = []
  let avisos = 0
  marcarAbriuEAvisarDepois(7, () => avisos++, (f) => agendados.push(f), a)
  assert.equal(lerAbriuWhatsapp(7, a), true)
  assert.equal(avisos, 0)
  assert.equal(agendados.length, 1)
  agendados[0]()
  assert.equal(avisos, 1)
})

test('dica local de "já entrou" esconde a linha enquanto carrega (sem salto de layout)', () => {
  const base = { habilitado: true, carregando: true, group: null, joined: false, url: null, abriu: false }
  assert.equal(estadoLinhaWhatsapp({ ...base, dicaEntrou: true }), 'oculta')
  assert.equal(estadoLinhaWhatsapp({ ...base, dicaEntrou: false }), 'carregando')
  // O servidor manda: com os dados na mão, a dica não conta.
  assert.equal(
    estadoLinhaWhatsapp({ ...base, carregando: false, group: 'homens', url: 'x', dicaEntrou: true }),
    'entrar',
  )
})

test('dica "já entrou" por org: guarda, apaga e tolera armazenamento quebrado', () => {
  const a = armazenamentoFalso()
  assert.equal(lerDicaEntrouWhatsapp(7, a), false)
  guardarDicaEntrouWhatsapp(7, true, a)
  assert.equal(lerDicaEntrouWhatsapp(7, a), true)
  assert.equal(lerDicaEntrouWhatsapp(8, a), false)
  guardarDicaEntrouWhatsapp(7, false, a)
  assert.equal(lerDicaEntrouWhatsapp(7, a), false)
  const quebrado = {
    getItem: () => {
      throw new Error('SecurityError')
    },
    setItem: () => {
      throw new Error('QuotaExceededError')
    },
    removeItem: () => {
      throw new Error('SecurityError')
    },
  }
  assert.equal(lerDicaEntrouWhatsapp(7, quebrado), false)
  assert.doesNotThrow(() => guardarDicaEntrouWhatsapp(7, true, quebrado))
  assert.doesNotThrow(() => guardarDicaEntrouWhatsapp(7, false, quebrado))
})
