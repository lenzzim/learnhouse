import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import * as lucide from 'lucide-react'
import { ICONES } from './areas.ts'

// O .tsx não carrega sob o node; lê-se o texto do mapa (nome -> componente).
const fonte = readFileSync(new URL('../../components/Discipulei/Areas/iconesArea.tsx', import.meta.url), 'utf8')
const mapa = Object.fromEntries([...fonte.matchAll(/^\s*'([a-z-]+)':\s*([A-Za-z0-9]+),?\s*$/gm)].map((m) => [m[1], m[2]]))

test('o mapa tem exatamente os nomes de ICONES', () => {
  assert.deepEqual(Object.keys(mapa).sort(), [...ICONES].sort())
})

test('todo componente do mapa existe de verdade no lucide-react instalado', () => {
  for (const [nome, componente] of Object.entries(mapa)) {
    assert.ok(lucide[componente], `"${nome}" aponta para ${componente}, que o lucide-react não exporta`)
  }
})
