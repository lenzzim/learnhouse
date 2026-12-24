# Versículo do dia Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show a "Versículo do dia" card at the top of the Hoje screen. The reference comes from the YouVersion verse of the day, with Discipulei's own 366-item list as the fallback.

**Architecture:**
- The API resolves today's reference only, never the text: YouVersion first, the own list when that fails. It caches the result per Brasília day in process.
- The web card reads the text through the existing Bible proxy path, the same one used by the passagem card and the reader.

**Tech Stack:** FastAPI + httpx (API), Next.js 16 / React 19 / TanStack Query / Tailwind 4 / i18next (web), pytest, bun test / node --test.

**Spec:** `docs/superpowers/specs/2026-12-24-versiculo-do-dia-design.md`

## Global Constraints

- **YouVersion key.** `YOUVERSION_API_KEY` is read only on the server. It never goes to logs, responses, cache keys or the browser. No `NEXT_PUBLIC_*`.
- **YouVersion calls.**
  - Reuse `src/services/biblia/youversion.py` `_get_api`, which carries the key header, the daily quota `YOUVERSION_DAILY_LIMIT` and the error mapping.
  - Tests use `youversion.TRANSPORTE = httpx.MockTransport(...)` and never touch the network.
- **Endpoint response.** The endpoint returns only `dia`, `ref` and `fonte`. It never returns Bible text, `image_id`, or anything from the YouVersion response other than the normalized reference.
- **Licensed versions.** Text is shown only through the existing proxy path, with attribution. "Anotar" stores only the reference for licensed versions, which is the existing `montarCitacao` behaviour.
- **Day and time.** The day is the Brasília date: `ZoneInfo("America/Sao_Paulo")`. The day of the year is `date.timetuple().tm_yday`, from 1 to 366.
- **Visual.** The visual is Discipulei's own: no YouVersion images, texts, icons or layout copied.
- **Dependencies.** No new dependency.
- **i18n.**
  - New keys go in `locales/pt.json`, `en.json`, `es.json` and `ar.json`.
  - RTL uses logical classes (`ps`, `me`, `border-s`) and `<bdi>` for mixed text.
- **Fallback list.**
  - It ships as a **proposal**: `"status": "PROPOSTA — o dono revisa e decide"`.
  - The ministerial choice is the owner's.
  - Never copy YouVersion's VOTD sequence.
- **Commits.** Each commit ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No push.

## Review Focus

1. **Unusable `passage_id`.** YouVersion may return a range across chapters, a `+`-joined list, an unknown book, a verse that doesn't exist, or junk. Expected: the own list's item for the day, never a 500. Pinned in Task 2, `test_passage_id_inutilizavel_cai_na_lista`.
2. **YouVersion unavailable.** No key, 401/403, 429, network error or timeout. Expected: the list's item, the same day, with a retry after 30 min and no exception reaching the client. Pinned in Task 2, `test_falha_da_youversion_usa_lista_e_tenta_de_novo`.
3. **Day boundary.** 02:59Z and 03:00Z fall on different Brasília days, and 31 Dec of a leap year is day 366. Expected: each day has an item, and the cache does not carry yesterday's verse into today. Pinned in Task 1 `test_dia_366_tem_item` and Task 2 `test_virada_do_dia_troca_o_versiculo`.
4. **Licensed reader version (NVI).** Expected: the text comes through the proxy with the credit line, and "Anotar" passes the version actually shown. Pinned in Task 3 source test `cartao usa useTextoDoTrecho e mostra credito`.
5. **PWA resumed the next morning.** Expected: today's verse, not yesterday's. Pinned in Task 3: the query key includes `diaBrasilia()` and `refetchOnWindowFocus: true`, in a source test.

---

### Task 1: Fallback list of 366 verses (content + loader)

**Files:**
- Create: `apps/api/src/services/biblia/versiculos_do_dia.json`
- Create: `apps/api/src/services/biblia/versiculo_do_dia.py`, the loader part only in this task.
- Create: `docs/superpowers/plans/2026-12-24-versiculo-do-dia-lista-revisao.md`, the owner's review table.
- Test: `apps/api/src/tests/services/test_versiculo_do_dia_lista.py`

**Interfaces:**
- Produces:
  - `ListaInvalida(Exception)`
  - `carregar_lista_versiculos(caminho: Path | None = None) -> tuple[str, ...]`: cached when `caminho` is None; raises `ListaInvalida`.
  - `item_da_lista(itens: Sequence[str], dia: date) -> str`: returns `itens[dia.timetuple().tm_yday - 1]`.
  - `ref_valida(codigo: str) -> bool`: true when `ler_codigo` parses it, the book, chapter and verses exist, the code is one chapter, and it has 1 to 3 verses.

**JSON shape:** `{"versao": 1, "status": "PROPOSTA — o dono revisa e decide", "itens": ["JHN.3.16", "PSA.23.1-3", ...]}`
- Exactly 366 strings.
- The code format is the one `src/services/biblia/referencias.ler_codigo` accepts, as in `services/passagem/lista.json` (`"MRK.1.1-8"`).

**Content rules for the 366 items:**
- **Sources.** Draw from widely known and public "most popular verse" lists: YouVersion's yearly top-verse announcements, OpenBible.info's popular verses, and verses commonly memorized in Brazilian churches.
- **No copying.** Do not reproduce YouVersion's verse-of-the-day sequence or any single source's ranking order.
- **Spread.**
  - Spread Old and New Testament, roughly 40/60.
  - Never the same book on two consecutive days.
  - Psalms and Proverbs at most about 1 in 6 days.
- **Size.** Prefer single verses. Use 2 or 3 verses only when one verse doesn't stand alone, as in "Fp 4:6-7".
- **Content.** Avoid verses that read as threats or guilt out of context. The tone is welcoming, as in the passagem list.
- **Dates.**
  - Days 359 and 360, which hold 25 Dec in common and leap years, get Christmas verses: Lc 2:10-11 and Is 9:6.
  - Day 1 gets a beginning verse, such as Lm 3:22-23.

**Review table:**
- A Markdown table: `| Dia do ano | Data (ano comum) | Referência | Tema (2–4 palavras) |`.
- A header explaining the sources, the rules, and that the owner reviews and decides.
- No Bible text, because version texts are copyrighted.

- [ ] **Step 1: Write the failing tests** in `test_versiculo_do_dia_lista.py`:
  - `test_lista_real_tem_366_itens_validos_sem_repeticao`:
    - `itens = carregar_lista_versiculos()`;
    - `len(itens) == 366`;
    - `len(set(itens)) == 366`;
    - `all(ref_valida(i) for i in itens)`.
  - `test_lista_real_e_proposta`: the JSON `status` starts with `"PROPOSTA"`.
  - `test_livros_seguidos_nao_se_repetem`: no `i` has the same book prefix as `i+1`.
  - `test_dia_366_tem_item`: `item_da_lista(itens, date(2028, 12, 31)) == itens[365]`, and `item_da_lista(itens, date(2027, 1, 1)) == itens[0]`.
  - `test_ref_valida`:
    - true: `"JHN.3.16"`, `"PHP.4.6-7"`, `"PSA.23.1-3"`;
    - false: `"JHN.3.37"`, `"JHN.3.16-20"` (more than 3 verses), `"JHN.3"`, `"XXX.1.1"`, `""`.
  - `test_arquivo_invalido`, using `tmp_path`, raises `ListaInvalida` for:
    - 365 items;
    - a duplicate;
    - an invalid ref;
    - a missing `itens` key;
    - non-JSON.
- [ ] **Step 2: Run, expect FAIL** (module missing):
  `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest src/tests/services/test_versiculo_do_dia_lista.py -q -p no:cacheprovider`
- [ ] **Step 3: Implement the loader** in `versiculo_do_dia.py`, mirroring `services/passagem/lista.py`: `lru_cache` on the default path, and strict validation in the loader so a bad file fails loudly. Then write the JSON and the review table.
- [ ] **Step 4: Run, expect PASS.** Same command.
- [ ] **Step 5: Commit** with `feat(api): lista de reserva do versículo do dia (proposta)`.

### Task 2: Today's reference — YouVersion first, list as fallback, endpoint

**Files:**
- Modify: `apps/api/src/services/biblia/versiculo_do_dia.py`
- Modify: `apps/api/src/routers/biblia.py`. Add the route before any `/{versao}/...` route that could capture the path; check the declaration order.
- Test: `apps/api/src/tests/services/test_versiculo_do_dia.py` and a router test next to the existing biblia router tests (`grep -rln "biblia" src/tests/routers`).

**Interfaces:**
- Consumes:
  - from Task 1: `carregar_lista_versiculos`, `item_da_lista`, `ref_valida`;
  - from `youversion.py`: `_get_api(caminho)`, `ErroBiblia`, `chave_configurada()`.
- Produces:
  - `normalizar_passage_id(valor: object) -> str | None`:
    - `"JHN.3.16"` → `"JHN.3.16"`;
    - `"JHN.3.16-17"` → `"JHN.3.16-17"`;
    - `"JHN.3.16-JHN.3.17"` → `"JHN.3.16-17"`;
    - anything else, or anything that fails `ref_valida`, → `None`. This covers cross-chapter ranges, `+` lists, a whole chapter, more than 3 verses, an unknown book, non-strings and an empty value.
  - `dia_brasilia(agora: datetime) -> date`
  - `async obter_versiculo_do_dia(agora: datetime | None = None) -> VersiculoDoDia`, where `VersiculoDoDia` is a Pydantic model `{dia: str (ISO date), ref: str, fonte: Literal["youversion", "lista"]}`.
  - Route `GET /api/v1/biblia/versiculo-do-dia` → `VersiculoDoDia`, status 200 always.
- **Behaviour:**
  - No key: list item, no network call.
  - Otherwise, call `await _get_api(f"/v1/verse-of-the-days/{tm_yday}")`, with no language parameter.
  - Read `passage_id` from the body; also accept a `{"data": {...}}` envelope, as `youversion._corpo` does.
  - Normalize. If the result is `None`, use the list item.
  - Any `ErroBiblia` or unexpected exception: list item, logged with the status or type only, never the key or the URL query.
- **Cache:**
  - A module dict keyed by the Brasília day.
  - A `youversion` result is kept until the day changes.
  - A `lista` result caused by a failure is kept for 30 min (`RETENTAR_EM = 1800` s), then YouVersion is tried again.
  - A `lista` result caused by a missing key is kept until the day changes.
  - A helper `_limpar_cache()` exists for tests.
  - Concurrent first requests may each call once; no lock is needed.

- [ ] **Step 1: Write the failing tests.** Use `youversion.TRANSPORTE = httpx.MockTransport(handler)`, `monkeypatch.setenv("YOUVERSION_API_KEY", "teste")`, and `_limpar_cache()` in a fixture.
  - `test_usa_o_versiculo_da_youversion`:
    - the handler checks `request.url.path == "/v1/verse-of-the-days/358"` for `agora = datetime(2026, 12, 24, 15, tzinfo=timezone.utc)`;
    - it checks the `X-YVP-App-Key` header is present;
    - it returns `{"day": 358, "passage_id": "LUK.2.11", "image_id": null}`;
    - result: `ref == "LUK.2.11"`, `fonte == "youversion"`, `dia == "2026-12-24"`.
  - `test_passage_id_inutilizavel_cai_na_lista`: parametrize over `"JHN.3.16-4.2"`, `"JHN.3.16+JHN.3.18"`, `"JHN.3"`, `"XXX.1.1"`, `"JHN.3.99"`, `None`, `42`. Each gives `fonte == "lista"` and `ref == item_da_lista(carregar_lista_versiculos(), date(2026, 12, 24))`.
  - `test_normalizar_passage_id`: the mapping listed under Interfaces.
  - `test_sem_chave_nao_chama_a_rede`: `delenv`; the handler fails the test if called; result `fonte == "lista"`.
  - `test_falha_da_youversion_usa_lista_e_tenta_de_novo`:
    - the handler returns 500, then 200;
    - the first call at `t` gives `lista`;
    - a second call at `t + 10 min` gives `lista` and makes no new request (count the calls);
    - a third call at `t + 31 min` gives `youversion`.
  - `test_resultado_da_youversion_fica_no_dia`: two calls on the same day make one request.
  - `test_virada_do_dia_troca_o_versiculo`:
    - at `02:59Z` on 2026-12-25 the path is `/358`; at `03:00Z` it is `/359`;
    - the handler returns a different `passage_id` per day;
    - the two results differ, and their `dia` values are `2026-12-24` and `2026-12-25`.
  - `test_resposta_nao_vaza_nada`: the route's JSON keys are exactly `{"dia", "ref", "fonte"}`. This is the router test, through the app's test client as in the existing biblia router tests.
- [ ] **Step 2: Run, expect FAIL:**
  `...python.exe -m pytest src/tests/services/test_versiculo_do_dia.py <router test> -q -p no:cacheprovider`
- [ ] **Step 3: Implement** `normalizar_passage_id`, `dia_brasilia`, `obter_versiculo_do_dia` and the route.
- [ ] **Step 4: Run, expect PASS.** Also run `-k "biblia or youversion"` to check that no existing Bible route broke.
- [ ] **Step 5: Commit** with `feat(api): versículo do dia da YouVersion com lista de reserva`.

### Task 3: Web card on Hoje

**Files:**
- Create: `apps/web/components/Biblia/useTextoDoTrecho.ts`. Move `useTextoDaPassagem` from `components/Discipulei/Passagem/CartaoPassagem.tsx` (lines ~55–107) here as `useTextoDoTrecho(codigo: string | undefined): { versao: string; texto: Texto }`. Export the `Texto` type. Its behaviour stays identical: `comPrazo` / `PRAZO_FONTE_MS`, the fallback to the open version, `useFums`.
- Modify: `CartaoPassagem.tsx`, to import the moved hook. No behaviour change.
- Create: `apps/web/services/biblia/versiculoDoDia.ts`, with `export interface VersiculoDoDia { dia: string; ref: string; fonte: 'youversion' | 'lista' }` and `obterVersiculoDoDia(): Promise<VersiculoDoDia>`. Use `fetch(\`${getAPIUrl()}biblia/versiculo-do-dia\`)` with no auth header, and `errorHandling` as in `services/passagem/passagem.ts`.
- Create: `apps/web/components/Discipulei/VersiculoDoDia/CartaoVersiculo.tsx`
- Modify: `apps/web/app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx`. Render `<CartaoVersiculo className="mt-8" />` immediately before `<CartaoPassagem className="mt-8" />`.
- Modify: `apps/web/locales/{pt,en,es,ar}.json`, with the keys below.
- Test: `apps/web/tests/versiculoDoDia.test.mjs`, a source-level test in the style of `tests/passagem.test.mjs`. Plus `C:/Users/thele/.bun/bin/bun.exe test tests/passagem.test.mjs`, which must stay green after the hook move.

**Interfaces:**
- Consumes:
  - Task 2's route;
  - `diaBrasilia()`, `urlLeitor(ref)`, `urlTcdComCitacao(dia, ref, versao)` from `lib/discipulei/passagem.ts`;
  - `formatarReferencia`, `lerCodigoReferencia` from `lib/biblia/referencias.ts`;
  - `useNomesLivros` from `components/Biblia/useBibliaIdioma.ts`.
- **Card behaviour:**
  - **Query:** key `['discipulei', 'versiculo-do-dia', diaBrasilia()]`, `staleTime: 60 * 60 * 1000`, `refetchOnWindowFocus: true`, `retry: 1`.
  - **Loading:** a skeleton of fixed modest height (`min-h-[9rem]`). The card is expected every day, unlike the passagem card.
  - **Query error with no data:** render `null`.
  - **Text ready:**
    - a heading `versiculo_dia.titulo`;
    - the verse text in the reader's serif style, as `CartaoPassagem` renders verses;
    - the reference via `formatarReferencia(lerCodigoReferencia(ref), false, nomes)`, wrapped in `<bdi>`;
    - the credit line under the same condition as `CartaoPassagem`: licensed or recuou, with `copyrightCurto`;
    - the actions "Ler o capítulo" (`urlLeitor` with the chapter code `BOOK.C`) and "Anotar" (`urlTcdComCitacao(diaBrasilia(), ref, versaoMostrada)`), where `versaoMostrada` is the version actually rendered, `pronto.versao`.
  - **Text error:** the reference, the line `versiculo_dia.erro_texto` and "Ler o capítulo" only.
  - **Style:** Discipulei's existing tokens and classes from `CartaoPassagem` (`PAINEL`, `FOCO`, `BOTAO_*`). No YouVersion images or layout copied.
- **i18n keys:**
  - `versiculo_dia.titulo`: "Versículo do dia" / "Verse of the day" / "Versículo del día" / "آية اليوم"
  - `versiculo_dia.ler_capitulo`: "Ler o capítulo" / "Read the chapter" / "Leer el capítulo" / "اقرأ الأصحاح"
  - `versiculo_dia.anotar`: "Anotar" / "Take a note" / "Anotar" / "دوّن ملاحظة"
  - `versiculo_dia.erro_texto`: "Não foi possível carregar o texto agora." / "Couldn't load the text right now." / "No se pudo cargar el texto ahora." / "تعذّر تحميل النص الآن."

- [ ] **Step 1: Write the failing tests** in `tests/versiculoDoDia.test.mjs`, reading the sources as text:
  - `cartao usa useTextoDoTrecho e mostra credito`: `CartaoVersiculo.tsx` imports `useTextoDoTrecho` and contains `copyrightCurto`.
  - `query troca no dia e no foco`: it contains `diaBrasilia()` inside the query key and `refetchOnWindowFocus: true`.
  - `anotar usa a versao mostrada`: the `urlTcdComCitacao(` call uses `pronto` / the rendered version, not the requested one.
  - `hoje mostra o versiculo antes da passagem`: in `hoje.tsx`, the index of `<CartaoVersiculo` is less than the index of `<CartaoPassagem`.
  - `servico sem token`: `services/biblia/versiculoDoDia.ts` calls `biblia/versiculo-do-dia` and does not use `RequestBodyWithAuthHeader`.
  - `chaves nos quatro idiomas`: each locale has the four `versiculo_dia.*` keys, non-empty.
  - `passagem segue com o hook movido`: `CartaoPassagem.tsx` imports `useTextoDoTrecho` and no longer defines `useTextoDaPassagem`.
- [ ] **Step 2: Run, expect FAIL:** `C:/Users/thele/.bun/bin/bun.exe test tests/versiculoDoDia.test.mjs`
- [ ] **Step 3: Implement** the hook move, the service, the card, the Hoje placement and the locales.
- [ ] **Step 4: Run, expect PASS.**
  - `bun test tests/versiculoDoDia.test.mjs tests/passagem.test.mjs`.
  - The full `bun test tests`. Known base failures: "ar.json covers every en.json key", and 2 Bible tests in CRLF worktrees.
  - `tsc --noEmit -p .`, which needs the node_modules junction.
  - If feasible, screenshots of Hoje at 390 px, light and dark, pt and ar, into the session scratchpad, for the controller.
- [ ] **Step 5: Commit** with `feat(web): cartão do versículo do dia na Hoje`.
