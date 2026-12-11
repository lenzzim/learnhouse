import { PaginaDia } from '@components/Caderno/PaginaDia'

/** /caderno/dia/<YYYY-MM-DD>: todas as notas do dia (TCD primeiro). */
export default async function DiaPage(props: { params: Promise<{ data: string }> }) {
  const { data } = await props.params
  return <PaginaDia data={data} />
}
