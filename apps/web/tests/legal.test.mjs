import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, existsSync } from 'node:fs'
import {
  VERSOES_LEGAIS,
  IDADE_MINIMA,
  temIdadeMinima,
  diasNoMes,
  ajustarDia,
  aniversarioHoje,
  mostrarPedidoDia,
  diasDoPedido,
  mostrarParabens,
  lerCabecalho,
  validarCamposLegais,
  CODIGOS_PORTAO,
  EVENTO_PORTAO_LEGAL,
  chaveErroLegal,
  codigoPortaoLegal,
  montarNascimento,
} from '../lib/discipulei/legal.ts'

test('idade mínima é 16 e conta só a partir do mês seguinte ao aniversário', () => {
  assert.equal(IDADE_MINIMA, 16)
  assert.equal(temIdadeMinima('2010-12', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('2010-12', new Date(2027, 0, 1)), true)
  assert.equal(temIdadeMinima('2010-11', new Date(2026, 11, 22)), true)
})

test('mês ausente ou inválido não tem idade mínima', () => {
  assert.equal(temIdadeMinima(null, new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima(undefined, new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('2010-13', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('abc', new Date(2026, 11, 22)), false)
})

for (const [nome, arquivo] of [
  ['termos', 'content/legal/termos.md'],
  ['privacidade', 'content/legal/privacidade.md'],
]) {
  test(`cabeçalho de ${nome} bate com a versão vigente`, () => {
    const c = lerCabecalho(readFileSync(arquivo, 'utf8'))
    assert.equal(c.versao, VERSOES_LEGAIS[nome])
    assert.match(c.vigenteDesde, /^\d{4}-\d{2}-\d{2}$/)
    assert.ok(c.corpo.includes('PROPOSTA'))
    assert.ok(!c.corpo.startsWith('---'))
  })
}

test('lerCabecalho sem front matter devolve versão 0 e corpo inteiro', () => {
  const c = lerCabecalho('# Só texto')
  assert.equal(c.versao, 0)
  assert.equal(c.vigenteDesde, '')
  assert.equal(c.corpo, '# Só texto')
})

test('validarCamposLegais', () => {
  const hoje = new Date(2026, 11, 22)
  assert.deepEqual(
    validarCamposLegais({ birth_month: '', aceitou_termos: false, consentiu_fe: false }, hoje),
    {
      birth_month: 'legal.erros.data_obrigatoria',
      aceitou_termos: 'legal.erros.aceite_obrigatorio',
      consentiu_fe: 'legal.erros.fe_obrigatoria',
    },
  )
  assert.deepEqual(
    validarCamposLegais({ birth_month: '2011-06', birth_day: 10, aceitou_termos: true, consentiu_fe: true }, hoje),
    { birth_month: 'legal.erros.menor_16' },
  )
  assert.deepEqual(
    validarCamposLegais({ birth_month: '1990-01', birth_day: 10, aceitou_termos: true, consentiu_fe: true }, hoje),
    {},
  )
})

test('portão e códigos de erro', () => {
  assert.deepEqual([...CODIGOS_PORTAO], ['TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE'])
  assert.equal(EVENTO_PORTAO_LEGAL, 'discipulei:portao-legal')
  assert.equal(chaveErroLegal('UNDER_MIN_AGE'), 'legal.erros.under_min_age')
  for (const c of [
    'TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE', 'TERMS_VERSION_OUTDATED',
    'FAITH_CONSENT_REQUIRED', 'BIRTH_MONTH_REQUIRED', 'UNDER_MIN_AGE', 'DELETION_FORBIDDEN',
    'DELETION_NOT_PENDING', 'DELETION_CONFIRMATION_MISMATCH', 'DELETION_REQUEST_NOT_FOUND',
    'USER_NOT_FOUND',
  ]) {
    assert.equal(chaveErroLegal(c), `legal.erros.${c.toLowerCase()}`)
  }
  assert.equal(chaveErroLegal('OUTRO'), null)
})

test('requests.ts dispara o evento do portão', () => {
  const src = readFileSync('services/utils/ts/requests.ts', 'utf8')
  assert.ok(src.includes('EVENTO_PORTAO_LEGAL'))
})

test('rodapé legal aponta para os textos do Discipulei, não para learnhouse.io', () => {
  const src = readFileSync('components/Footers/LegalFooters.tsx', 'utf8')
  assert.ok(!src.includes('learnhouse.io'))
  assert.ok(src.includes("'/termos'"))
  assert.ok(src.includes("'/privacidade'"))
  assert.ok(src.includes('SOURCE_URL'))
  assert.ok(src.includes('auth.terms_suffix'))
})

test('locales: textos do aceite sem LearnHouse e com sufixo', () => {
  const pt = JSON.parse(readFileSync('locales/pt.json', 'utf8'))
  assert.equal(pt.auth.terms_of_service, 'Termos de uso')
  assert.equal(pt.auth.terms_suffix, 'do Discipulei')
  const arquivos = readdirSync('locales').filter((f) => f.endsWith('.json'))
  assert.ok(arquivos.length >= 22)
  for (const f of arquivos) {
    const j = JSON.parse(readFileSync(`locales/${f}`, 'utf8'))
    assert.ok(!j.auth.terms_text.includes('LearnHouse'), `${f} terms_text`)
    assert.equal(typeof j.auth.terms_suffix, 'string', `${f} terms_suffix`)
  }
})

test('locales pt/en/es têm o bloco legal das páginas públicas', () => {
  for (const l of ['pt', 'en', 'es']) {
    const j = JSON.parse(readFileSync(`locales/${l}.json`, 'utf8'))
    for (const k of ['titulo_termos', 'titulo_privacidade', 'versao_vigente', 'voltar']) {
      assert.ok(j.legal?.[k], `${l} legal.${k}`)
    }
    assert.ok(j.legal.versao_vigente.includes('{versao}') && j.legal.versao_vigente.includes('{data}'))
  }
})

test('next.config.js inclui os textos legais no standalone', () => {
  assert.ok(readFileSync('next.config.js', 'utf8').includes('content/legal'))
})

test('páginas /termos e /privacidade existem fora de (withmenu)', () => {
  for (const p of ['termos', 'privacidade']) {
    assert.ok(existsSync(`app/orgs/[orgslug]/${p}/page.tsx`), p)
    assert.ok(!existsSync(`app/orgs/[orgslug]/(withmenu)/${p}/page.tsx`), p)
  }
})

test('route.ts repassa os campos legais no backendBody', () => {
  const src = readFileSync('app/api/signup/route.ts', 'utf8')
  const trecho = src.slice(src.indexOf('const backendBody'))
  for (const k of ['birth_month', 'terms_version', 'privacy_version', 'faith_consent']) {
    assert.ok(trecho.includes(k), k)
    assert.ok(src.slice(0, src.indexOf('const backendBody')).includes(k), `${k} em SignupBody/desestruturação`)
  }
  const auth = readFileSync('services/auth/auth.ts', 'utf8')
  for (const k of ['birth_month', 'terms_version', 'privacy_version', 'faith_consent']) assert.ok(auth.includes(k), `auth.ts ${k}`)
})

test('OpenSignup e InviteOnlySignUp usam CamposLegais e validarCamposLegais', () => {
  for (const f of ['OpenSignup', 'InviteOnlySignUp']) {
    const src = readFileSync(`app/auth/signup/${f}.tsx`, 'utf8')
    assert.ok(src.includes('CamposLegais'), `${f} CamposLegais`)
    assert.ok(src.includes('validarCamposLegais'), `${f} validarCamposLegais`)
    assert.ok(src.includes('chaveErroLegal'), `${f} chaveErroLegal`)
    assert.ok(src.includes('VERSOES_LEGAIS.termos') && src.includes('faith_consent'), `${f} envio`)
  }
})

test('locales têm legal.campos e as 15 chaves legal.erros', () => {
  const erros = [
    'data_obrigatoria', 'menor_16', 'aceite_obrigatorio', 'fe_obrigatoria',
    'terms_acceptance_required', 'account_blocked_age', 'terms_version_outdated',
    'faith_consent_required', 'birth_month_required', 'under_min_age',
    'deletion_forbidden', 'deletion_not_pending', 'deletion_confirmation_mismatch',
    'deletion_request_not_found', 'user_not_found',
  ]
  for (const l of ['pt', 'en', 'es']) {
    const j = JSON.parse(readFileSync(`locales/${l}.json`, 'utf8'))
    for (const k of ['nascimento', 'nascimento_ajuda', 'dia', 'mes', 'ano', 'aceite', 'fe']) assert.ok(j.legal.campos?.[k], `${l} campos.${k}`)
    for (const k of erros) assert.ok(j.legal.erros?.[k], `${l} erros.${k}`)
    if (l === 'pt') assert.ok(j.legal.campos.fe.includes('art. 11'))
  }
})

test('AccountDangerZone usa PedidoExclusao e não importa deleteAccount', () => {
  const src = readFileSync('components/Objects/Account/subpages/AccountDangerZone.tsx', 'utf8')
  assert.ok(!src.includes('deleteAccount'), 'sem deleteAccount')
  assert.ok(src.includes('PedidoExclusao'), 'PedidoExclusao')
})

test('página /account do hub usa o pedido de exclusão, sem apagar na hora', () => {
  const src = readFileSync('app/(hub)/account/page.tsx', 'utf8')
  assert.ok(src.includes('AccountDangerZone'), 'AccountDangerZone')
  assert.ok(!src.includes('deleteUser'), 'sem deleteUser')
  assert.ok(!existsSync('app/(hub)/account/_lib/deleteUser.ts'))
  assert.ok(!existsSync('services/settings/deleteAccount.ts'))
})

test('montarNascimento: par completo, mês vazio até ano e mês, dia impossível vira null', () => {
  assert.deepEqual(montarNascimento('', '', 31), { birth_month: '', birth_day: 31 })
  assert.deepEqual(montarNascimento('1995', '', 31), { birth_month: '', birth_day: 31 })
  assert.deepEqual(montarNascimento('1995', '01', 31), { birth_month: '1995-01', birth_day: 31 })
  assert.deepEqual(montarNascimento('1995', '02', 31), { birth_month: '1995-02', birth_day: null })
  assert.deepEqual(montarNascimento('1995', '02', null), { birth_month: '1995-02', birth_day: null })
})

test('cadastros aplicam a mudança dos campos legais numa atualização só', () => {
  for (const f of ['OpenSignup', 'InviteOnlySignUp']) {
    const src = readFileSync(`app/auth/signup/${f}.tsx`, 'utf8')
    assert.ok(src.includes('formik.setValues((v) => ({ ...v, ...mudanca }))'), `${f} setValues`)
    assert.ok(!src.includes('formik.setFieldValue(campo'), `${f} setFieldValue por campo`)
  }
})

test('nenhum código do app chama a rota antiga DELETE users/user_id/', () => {
  const achados = []
  const andar = (dir) => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const p = `${dir}/${e.name}`
      if (e.isDirectory()) andar(p)
      else if (/\.(ts|tsx)$/.test(e.name) && readFileSync(p, 'utf8').includes('users/user_id/')) achados.push(p)
    }
  }
  for (const d of ['app', 'components', 'services', 'lib']) if (existsSync(d)) andar(d)
  assert.deepEqual(achados, [])
})

test('/excluir-conta é pública, fora de (withmenu), com os marcadores do dono', () => {
  const p = 'app/orgs/[orgslug]/excluir-conta/page.tsx'
  assert.ok(existsSync(p))
  assert.ok(!existsSync('app/orgs/[orgslug]/(withmenu)/excluir-conta/page.tsx'))
  const src = readFileSync(p, 'utf8')
  assert.ok(src.includes('PaginaLegal'))
  const pt = JSON.parse(readFileSync('locales/pt.json', 'utf8'))
  const txt = JSON.stringify(pt.legal.exclusao)
  assert.ok(txt.includes('[DONO: prazo da exclusão — proposta 15 dias]'))
  assert.ok(txt.includes('[DONO: e-mail de contato]'))
  assert.ok(txt.includes('Entrar para pedir'))
})

test('settings de usuários tem a subpágina exclusoes com PedidosExclusaoAdmin', () => {
  const src = readFileSync('app/orgs/[orgslug]/dash/users/settings/[subpage]/page.tsx', 'utf8')
  assert.ok(src.includes("'exclusoes'"))
  assert.ok(src.includes('PedidosExclusaoAdmin'))
})

test('PedidosExclusaoAdmin conclui com confirmação e traduz erros; PedidoExclusao pede e cancela', () => {
  const admin = readFileSync('components/Discipulei/Legal/PedidosExclusaoAdmin.tsx', 'utf8')
  assert.ok(admin.includes('concluirExclusao') && admin.includes('listarPedidosExclusao'))
  assert.ok(admin.includes('can_conclude') && admin.includes('chaveErroLegal'))
  assert.ok(admin.includes('POR_PAGINA = 20'))
  const ped = readFileSync('components/Discipulei/Legal/PedidoExclusao.tsx', 'utf8')
  for (const k of ['obterPedidoExclusao', 'pedirExclusao', 'cancelarPedidoExclusao']) assert.ok(ped.includes(k), k)
})

test('locales têm legal.exclusao e legal.admin nos três idiomas', () => {
  for (const l of ['pt', 'en', 'es']) {
    const j = JSON.parse(readFileSync(`locales/${l}.json`, 'utf8'))
    for (const k of ['texto', 'pedir', 'enviado_em', 'cancelar', 'confirmar', 'entrar', 'sem_acesso', 'prazo']) {
      assert.ok(j.legal.exclusao?.[k], `${l} exclusao.${k}`)
    }
    for (const k of ['titulo', 'concluir', 'aviso', 'digite', 'vazio_pending', 'abas']) {
      assert.ok(j.legal.admin?.[k], `${l} admin.${k}`)
    }
    for (const a of ['pending', 'done', 'canceled']) assert.ok(j.legal.admin.abas[a], `${l} abas.${a}`)
  }
})

test('validarCamposLegais sem exigir nascimento não cobra birth_month', () => {
  const v = { birth_month: '', birth_day: null, aceitou_termos: true, consentiu_fe: true }
  const hoje = new Date(2026, 11, 22)
  assert.equal(validarCamposLegais(v, hoje, false).birth_month, undefined)
  assert.equal(validarCamposLegais(v, hoje).birth_month, 'legal.erros.data_obrigatoria')
})

test('layout (withmenu) monta PortaoLegal fora do modo chromeless', () => {
  const src = readFileSync('app/orgs/[orgslug]/(withmenu)/layout.tsx', 'utf8')
  assert.ok(src.includes('PortaoLegal'))
  assert.ok(/!chromeless && <PortaoLegal/.test(src))
})

test('PortaoLegal escuta o evento, trata blocked_age e legacy; telas existem', () => {
  const src = readFileSync('components/Discipulei/Legal/PortaoLegal.tsx', 'utf8')
  assert.ok(src.includes('EVENTO_PORTAO_LEGAL'))
  assert.ok(src.includes("'blocked_age'"))
  assert.ok(src.includes('legacy'))
  const aceite = readFileSync('components/Discipulei/Legal/TelaAceite.tsx', 'utf8')
  assert.ok(aceite.includes('aceitarTermos') && aceite.includes('needs_age') && aceite.includes('dispensavel'))
  const bloqueio = readFileSync('components/Discipulei/Legal/TelaBloqueioIdade.tsx', 'utf8')
  assert.ok(bloqueio.includes('PedidoExclusao') && bloqueio.includes('signOut'))
})

test('locales têm legal.portao e legal.bloqueio nos três idiomas', () => {
  for (const l of ['pt', 'en', 'es']) {
    const j = JSON.parse(readFileSync(`locales/${l}.json`, 'utf8'))
    for (const k of ['titulo', 'corpo', 'aceitar', 'agora_nao', 'sair']) assert.ok(j.legal.portao?.[k], `${l} portao.${k}`)
    for (const k of ['titulo', 'corpo', 'pedir_exclusao', 'sair']) assert.ok(j.legal.bloqueio?.[k], `${l} bloqueio.${k}`)
  }
  const pt = JSON.parse(readFileSync('locales/pt.json', 'utf8'))
  assert.equal(pt.legal.bloqueio.titulo, 'Sua conta está pausada')
  assert.equal(pt.legal.portao.titulo, 'Antes de continuar')
})

test('codigoPortaoLegal: só 403 com código do portão', () => {
  const corpo = (code) => ({ detail: { code, message: 'x' } })
  assert.equal(codigoPortaoLegal(403, corpo('TERMS_ACCEPTANCE_REQUIRED')), 'TERMS_ACCEPTANCE_REQUIRED')
  assert.equal(codigoPortaoLegal(403, corpo('ACCOUNT_BLOCKED_AGE')), 'ACCOUNT_BLOCKED_AGE')
  assert.equal(codigoPortaoLegal(403, corpo('OUTRO')), null)
  assert.equal(codigoPortaoLegal(422, { detail: [{ loc: ['body'], msg: 'x' }] }), null)
  assert.equal(codigoPortaoLegal(401, corpo('TERMS_ACCEPTANCE_REQUIRED')), null)
  assert.equal(codigoPortaoLegal(403, null), null)
  assert.equal(codigoPortaoLegal(403, { detail: 'texto' }), null)
})

test('getResponseMetadata também avisa o portão', () => {
  const src = readFileSync('services/utils/ts/requests.ts', 'utf8')
  const trecho = src.slice(src.indexOf('export const getResponseMetadata'))
  assert.ok(trecho.includes('avisarPortaoLegal('))
  assert.ok(src.includes('codigoPortaoLegal(status, corpo)'))
})

test('validarCamposLegais: TelaAceite deixa o menor de 16 seguir para o servidor', () => {
  const hoje = new Date(2026, 11, 22)
  const v = { birth_month: '2011-06', birth_day: 10, aceitou_termos: true, consentiu_fe: true }
  assert.equal(validarCamposLegais(v, hoje, true, false).birth_month, undefined)
  assert.equal(validarCamposLegais(v, hoje).birth_month, 'legal.erros.menor_16')
  assert.equal(validarCamposLegais({ ...v, birth_month: '' }, hoje, true, false).birth_month, 'legal.erros.data_obrigatoria')
})

test('temIdadeMinima com dia: 16 anos na própria data de aniversário', () => {
  assert.equal(temIdadeMinima('2010-12', new Date(2026, 11, 23), 23), true)
  assert.equal(temIdadeMinima('2010-12', new Date(2026, 11, 23), 24), false)
  assert.equal(temIdadeMinima('2010-12', new Date(2026, 11, 22), 23), false)
  assert.equal(temIdadeMinima('2010-11', new Date(2026, 11, 1), 30), true)
  assert.equal(temIdadeMinima('2010-12', new Date(2027, 0, 1), 31), true)
})

test('temIdadeMinima com dia: 29/02 conta a partir de 01/03 em ano não bissexto', () => {
  // 2084 é bissexto, 2100 não: o 16º aniversário cai em 01/03/2100
  assert.equal(temIdadeMinima('2084-02', new Date(2100, 1, 28), 29), false)
  assert.equal(temIdadeMinima('2084-02', new Date(2100, 2, 1), 29), true)
  // 2012 -> 2028, ambos bissextos: vale em 29/02
  assert.equal(temIdadeMinima('2012-02', new Date(2028, 1, 29), 29), true)
  assert.equal(temIdadeMinima('2012-02', new Date(2028, 1, 28), 29), false)
  // 29/02 não existe em 2010
  assert.equal(temIdadeMinima('2010-02', new Date(2030, 0, 1), 29), false)
})

test('temIdadeMinima com dia inválido ou mês inválido é false', () => {
  assert.equal(temIdadeMinima('2010-12', new Date(2030, 0, 1), 0), false)
  assert.equal(temIdadeMinima('2010-12', new Date(2030, 0, 1), 32), false)
  assert.equal(temIdadeMinima('2010-13', new Date(2030, 0, 1), 5), false)
  assert.equal(temIdadeMinima('2010-12', new Date(2030, 0, 1), null), true)
})

test('diasNoMes', () => {
  assert.equal(diasNoMes(2026, 2), 28)
  assert.equal(diasNoMes(2024, 2), 29)
  assert.equal(diasNoMes(2100, 2), 28)
  assert.equal(diasNoMes(2000, 2), 29)
  assert.equal(diasNoMes(2026, 4), 30)
  assert.equal(diasNoMes(2026, 12), 31)
})

test('ajustarDia limpa o dia que não existe no mês', () => {
  assert.equal(ajustarDia(31, 2026, 2), null)
  assert.equal(ajustarDia(31, 2026, 4), null)
  assert.equal(ajustarDia(29, 2026, 2), null)
  assert.equal(ajustarDia(29, 2024, 2), 29)
  assert.equal(ajustarDia(29, null, 2), 29)
  assert.equal(ajustarDia(30, 2026, 4), 30)
  assert.equal(ajustarDia(null, 2026, 4), null)
  assert.equal(ajustarDia(10, 2026, null), 10)
  assert.equal(ajustarDia(31, 2026, null), 31)
  assert.equal(ajustarDia(0, 2026, 4), null)
})

test('aniversarioHoje usa a data local e trata 29/02', () => {
  assert.equal(aniversarioHoje('02-29', new Date(2026, 1, 28)), true)
  assert.equal(aniversarioHoje('02-29', new Date(2026, 2, 1)), false)
  assert.equal(aniversarioHoje('02-29', new Date(2028, 1, 28)), false)
  assert.equal(aniversarioHoje('02-29', new Date(2028, 1, 29)), true)
  assert.equal(aniversarioHoje('12-23', new Date(2026, 11, 23, 23, 59)), true)
  assert.equal(aniversarioHoje('12-23', new Date(2026, 11, 24, 0, 0)), false)
  assert.equal(aniversarioHoje(null, new Date(2026, 11, 23)), false)
  assert.equal(aniversarioHoje(undefined, new Date(2026, 11, 23)), false)
  assert.equal(aniversarioHoje('abc', new Date(2026, 11, 23)), false)
  assert.equal(aniversarioHoje('13-01', new Date(2026, 11, 23)), false)
})

test('validarCamposLegais: sem dia ou sem mês pede a data completa', () => {
  const hoje = new Date(2026, 11, 22)
  const ok = { aceitou_termos: true, consentiu_fe: true }
  assert.equal(validarCamposLegais({ ...ok, birth_month: '1990-01', birth_day: null }, hoje).birth_month, 'legal.erros.data_obrigatoria')
  assert.equal(validarCamposLegais({ ...ok, birth_month: '', birth_day: 5 }, hoje).birth_month, 'legal.erros.data_obrigatoria')
  assert.equal(validarCamposLegais({ ...ok, birth_month: '1990-01', birth_day: 5 }, hoje).birth_month, undefined)
  assert.equal(validarCamposLegais({ ...ok, birth_month: '1990-01', birth_day: null }, hoje, false).birth_month, undefined)
  // 16 anos na própria data de aniversário
  assert.equal(validarCamposLegais({ ...ok, birth_month: '2010-12', birth_day: 22 }, hoje).birth_month, undefined)
  assert.equal(validarCamposLegais({ ...ok, birth_month: '2010-12', birth_day: 23 }, hoje).birth_month, 'legal.erros.menor_16')
})

test('pedido do dia: só para quem tem mês, não tem dia e não fechou', () => {
  const semDia = { birth_day_known: false, needs_age: false }
  assert.equal(mostrarPedidoDia(semDia, false), true)
  assert.equal(mostrarPedidoDia(semDia, true), false)
  assert.equal(mostrarPedidoDia({ birth_day_known: true, needs_age: false }, false), false)
  // sem mês a API recusa o dia sozinho: quem pede a data completa é o portão
  assert.equal(mostrarPedidoDia({ birth_day_known: false, needs_age: true }, false), false)
  assert.equal(mostrarPedidoDia(undefined, false), false)
})

test('parabéns: no dia, até ser fechado naquele ano', () => {
  const hoje = new Date(2026, 11, 23)
  assert.equal(mostrarParabens('12-23', null, hoje), true)
  assert.equal(mostrarParabens('12-23', '2025', hoje), true)
  assert.equal(mostrarParabens('12-23', '2026', hoje), false)
  assert.equal(mostrarParabens('12-24', null, hoje), false)
  assert.equal(mostrarParabens(null, null, hoje), false)
  assert.equal(mostrarParabens(undefined, null, hoje), false)
})

test('título dos parabéns: saudação, palavra em destaque e só então o primeiro nome', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { aniversario } = JSON.parse(readFileSync(new URL(`../locales/${idioma}.json`, import.meta.url), 'utf8'))
    const { parabens_titulo: titulo, parabens_destaque: destaque } = aniversario
    assert.ok(titulo.includes(destaque), idioma)
    assert.ok(titulo.indexOf(destaque) + destaque.length < titulo.indexOf('{{nome}}'), idioma)
  }
  const pt = JSON.parse(readFileSync(new URL('../locales/pt.json', import.meta.url), 'utf8'))
  assert.equal(pt.aniversario.parabens_titulo, 'Feliz aniversário, {{nome}}')
})

test('grade do pedido do dia: só os dias do mês de nascimento; sem o dado, 31', () => {
  assert.deepEqual(diasDoPedido(28), Array.from({ length: 28 }, (_, i) => i + 1))
  assert.equal(diasDoPedido(30).at(-1), 30)
  assert.equal(diasDoPedido(null).length, 31)
  assert.equal(diasDoPedido(undefined).length, 31)
})
