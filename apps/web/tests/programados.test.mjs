import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { validarHorario, chaveDoStatus, dataEHoraLocal, textoParaTiptap } from '../lib/discipulei/programados.ts'

// Agora = 2026-12-21 12:00 UTC = 09:00 em Brasília.
const agora = new Date('2026-12-21T12:00:00Z')

test('4 min à frente é cedo, 5 min é válido', () => {
  assert.equal(validarHorario('2026-12-21T09:04', agora), 'cedo')
  assert.equal(validarHorario('2026-12-21T09:05', agora), null)
})

test('passado é cedo', () => {
  assert.equal(validarHorario('2026-12-20T09:00', agora), 'cedo')
})

test('90 dias exatos é válido, mais 1 min é longe', () => {
  // 2026-12-21 09:00 BRT + 90 dias = 2027-03-21 09:00 BRT
  assert.equal(validarHorario('2027-03-21T09:00', agora), null)
  assert.equal(validarHorario('2027-03-21T09:01', agora), 'longe')
})

test('entrada inválida', () => {
  assert.equal(validarHorario('abc', agora), 'invalido')
  assert.equal(validarHorario('', agora), 'invalido')
  assert.equal(validarHorario('2026-02-31T10:00', agora), 'invalido')
})

test('chaveDoStatus', () => {
  assert.equal(chaveDoStatus('pendente'), 'programados.status.pendente')
  assert.equal(chaveDoStatus('xyz'), 'programados.status.outro')
})

test('dataEHoraLocal', () => {
  assert.deepEqual(dataEHoraLocal('2026-12-24T18:30'), { data: '24/12/2026', hora: '18:30' })
})

test('textoParaTiptap: um parágrafo por linha', () => {
  assert.deepEqual(textoParaTiptap('a\n\nb'), {
    type: 'doc',
    content: [
      { type: 'paragraph', content: [{ type: 'text', text: 'a' }] },
      { type: 'paragraph' },
      { type: 'paragraph', content: [{ type: 'text', text: 'b' }] },
    ],
  })
})

const CHAVES = [
  'programados.opcao',
  'programados.campo',
  'programados.dica',
  'programados.erro.cedo',
  'programados.erro.longe',
  'programados.erro.invalido',
  'programados.toast',
  'programados.botao',
  'programados.status.pendente',
  'programados.status.publicando',
  'programados.status.publicado',
  'programados.status.cancelado',
  'programados.status.falhou',
  'programados.status.outro',
  'aviso.rotulo',
  'aviso.limite',
  'aviso.botao',
  'aviso.publicado',
  'programados.lista.titulo',
  'programados.lista.vazio',
  'programados.lista.carregando',
  'programados.lista.erro',
  'programados.lista.mostrar_encerrados',
  'programados.lista.filtro_espaco',
  'programados.lista.limpar_filtro',
  'programados.lista.quando',
  'programados.lista.aviso',
  'programados.lista.sem_titulo',
  'programados.lista.motivo',
  'programados.lista.editar',
  'programados.lista.cancelar',
  'programados.lista.confirmar_cancelar',
  'programados.lista.confirmar_dica',
  'programados.lista.voltar',
  'programados.lista.campo_titulo',
  'programados.lista.campo_texto',
  'programados.lista.dica_texto',
  'programados.lista.salvar',
  'programados.lista.salvo',
  'programados.lista.cancelado',
  'programados.lista.erro_editar',
  'programados.lista.erro_cancelar',
  'programados.lista.meus',
  'notificacao.aviso',
  'notificacao.aviso_generico',
  'notificacao.programado_falhou',
]

for (const lang of ['pt', 'en', 'es']) {
  test(`chaves de i18n existem em ${lang}`, () => {
    const json = JSON.parse(readFileSync(new URL(`../locales/${lang}.json`, import.meta.url), 'utf8'))
    for (const chave of CHAVES) {
      const valor = chave.split('.').reduce((o, k) => (o == null ? o : o[k]), json)
      assert.equal(typeof valor, 'string', `${lang}: falta ${chave}`)
      assert.ok(valor.length > 0, `${lang}: vazio ${chave}`)
    }
  })
}
