// node --test lib/discipulei/conviteInstalar.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'

const { emAppNativo, escolherConvite } = await import('./conviteInstalar.ts')

const UA_APP =
  'Mozilla/5.0 (Linux; Android 15; sdk_gphone64_x86_64 Build/AE3A.240806.043; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.219 Mobile Safari/537.36 DiscipuleiApp/0.1'
const UA_CHROME_ANDROID =
  'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36'
const UA_IPHONE =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1'
const UA_DESKTOP =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

const PLAY = 'https://play.google.com/store/apps/details?id=br.com.discipulei.app'
const APP_STORE = 'https://apps.apple.com/app/id000000000'

// --- emAppNativo ---------------------------------------------------------

test('o WebView do APK (marca DiscipuleiApp no user agent) conta como app nativo', () => {
  assert.equal(emAppNativo({ userAgent: UA_APP }), true)
})

test('Capacitor nativo conta como app mesmo sem a marca no user agent', () => {
  assert.equal(emAppNativo({ userAgent: UA_CHROME_ANDROID, capacitorNativo: true }), true)
})

test('Chrome, Safari e desktop comuns não são app nativo', () => {
  assert.equal(emAppNativo({ userAgent: UA_CHROME_ANDROID }), false)
  assert.equal(emAppNativo({ userAgent: UA_IPHONE }), false)
  assert.equal(emAppNativo({ userAgent: UA_DESKTOP, capacitorNativo: false }), false)
})

// --- escolherConvite -----------------------------------------------------

test('dentro do app nunca há convite, nem de loja nem de atalho', () => {
  assert.deepEqual(
    escolherConvite({ nativo: true, plataforma: 'android', linkPlay: PLAY, linkAppStore: APP_STORE }),
    { tipo: 'nenhum' },
  )
  assert.deepEqual(escolherConvite({ nativo: true, plataforma: 'ios' }), { tipo: 'nenhum' })
})

test('Android no navegador com link da Play: convite da loja só com a Play', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'android', linkPlay: PLAY, linkAppStore: APP_STORE }),
    { tipo: 'loja', lojas: [{ loja: 'play', url: PLAY }] },
  )
})

test('Android no navegador sem link da Play: nenhum convite (o atalho do navegador saiu)', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'android', linkPlay: '', linkAppStore: APP_STORE }),
    { tipo: 'nenhum' },
  )
})

test('iPhone no navegador com link da App Store: convite da loja só com a App Store', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'ios', linkPlay: PLAY, linkAppStore: APP_STORE }),
    { tipo: 'loja', lojas: [{ loja: 'app_store', url: APP_STORE }] },
  )
})

test('iPhone no navegador sem link da App Store: nenhum convite', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'ios', linkPlay: PLAY, linkAppStore: '' }),
    { tipo: 'nenhum' },
  )
})

test('computador com algum link: convite com as lojas que existirem', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'desktop', linkPlay: PLAY, linkAppStore: '' }),
    { tipo: 'loja', lojas: [{ loja: 'play', url: PLAY }] },
  )
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'desktop', linkPlay: PLAY, linkAppStore: APP_STORE }),
    { tipo: 'loja', lojas: [{ loja: 'play', url: PLAY }, { loja: 'app_store', url: APP_STORE }] },
  )
})

test('computador sem link: nenhum convite', () => {
  assert.deepEqual(escolherConvite({ nativo: false, plataforma: 'desktop' }), { tipo: 'nenhum' })
})

test('link que não é https é ignorado (não vira botão); espaços nas pontas saem', () => {
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'android', linkPlay: 'javascript:alert(1)' }),
    { tipo: 'nenhum' },
  )
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'android', linkPlay: 'http://play.google.com/x' }),
    { tipo: 'nenhum' },
  )
  assert.deepEqual(
    escolherConvite({ nativo: false, plataforma: 'android', linkPlay: '  ' + PLAY + '  ' }),
    { tipo: 'loja', lojas: [{ loja: 'play', url: PLAY }] },
  )
})
