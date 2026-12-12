import dayjs from 'dayjs'
import localizedFormat from 'dayjs/plugin/localizedFormat'
import { apiDateToIso, formatarDataCurta } from './datas-utc'

export { apiDateToIso, formatarDataCurta }

// `format('LLL')` (data e hora por extenso, na língua do dayjs) só funciona com este plugin;
// sem ele o token aparece literal na tela (ex.: "Analisar até LLL" na fila de moderação).
dayjs.extend(localizedFormat)

/**
 * Converte uma data vinda da API em dayjs, tratando como UTC as strings sem fuso.
 * Use no lugar de `dayjs(x.creation_date)` antes de `.fromNow()`/`.format()`.
 */
export function parseApiDate(value: string | number | Date | null | undefined) {
  return dayjs(apiDateToIso(value))
}
