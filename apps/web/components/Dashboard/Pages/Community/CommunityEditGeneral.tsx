'use client'
import React, { useState } from 'react'
import { useRouter } from 'next/navigation'
import { Formik, Form } from 'formik'
import * as Yup from 'yup'
import { useTranslation } from 'react-i18next'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { useCommunity, useCommunityDispatch } from '@components/Contexts/CommunityContext'
import { updateCommunity } from '@services/communities/communities'
import { revalidateTags } from '@services/utils/ts/requests'
import { useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/lib/query/keys'
import { Loader2 } from 'lucide-react'
import toast from 'react-hot-toast'
import { Label } from '@components/ui/label'
import { Input } from '@components/ui/input'
import { Textarea } from '@components/ui/textarea'
import { Switch } from '@components/ui/switch'
import { Button } from '@components/ui/button'
import { SECOES, ICONES, CORES } from '@/lib/communities/areas'
import { ICONES_AREA } from '@components/Discipulei/Areas/iconesArea'
import { CapaArea } from '@components/Discipulei/Areas/CapaArea'

const CommunityEditGeneral: React.FC = () => {
  const { t } = useTranslation()
  const router = useRouter()
  const session = useLHSession() as any
  const org = useOrg() as any
  const communityState = useCommunity()
  const dispatch = useCommunityDispatch()
  const community = communityState?.community
  const accessToken = session?.data?.tokens?.access_token

  const queryClient = useQueryClient()
  const [isSubmitting, setIsSubmitting] = useState(false)

  const validationSchema = Yup.object({
    name: Yup.string()
      .required(t('dashboard.courses.communities.general.form.name_required'))
      .min(3, t('dashboard.courses.communities.general.form.name_min_length'))
      .max(100, t('dashboard.courses.communities.general.form.name_max_length')),
    description: Yup.string().max(500, t('dashboard.courses.communities.general.form.description_max_length')),
    public: Yup.boolean(),
    ordem: Yup.number().nullable().integer().min(0).max(9999),
    frase: Yup.string().max(90),
  })

  if (!community) return null

  const initialValues = {
    name: community.name,
    description: community.description || '',
    public: community.public,
    secao: community.secao || '',
    ordem: community.ordem ?? ('' as number | ''),
    frase: community.frase || '',
    icone: community.icone || '',
    cor: community.cor || '',
  }

  const handleSubmit = async (values: typeof initialValues) => {
    setIsSubmitting(true)
    const loadingToast = toast.loading(t('dashboard.courses.communities.general.toasts.updating'))

    try {
      const result = await updateCommunity(
        community.community_uuid,
        {
          name: values.name,
          description: values.description || null,
          public: values.public,
          secao: values.secao || null,
          ordem: values.ordem === '' ? null : Number(values.ordem),
          frase: values.frase.trim() || null,
          icone: values.icone || null,
          cor: values.cor || null,
        },
        accessToken
      )

      if (result) {
        await revalidateTags(['communities'], org.slug)
        queryClient.invalidateQueries({ queryKey: queryKeys.community.list(org.id) })
        queryClient.invalidateQueries({ queryKey: queryKeys.community.detail(community.community_uuid) })
        if (dispatch) {
          dispatch({ type: 'setCommunity', payload: {
              ...community,
              ...values,
              secao: values.secao || null,
              ordem: values.ordem === '' ? null : Number(values.ordem),
              frase: values.frase.trim() || null,
              icone: values.icone || null,
              cor: values.cor || null,
            },
          })
        }
        toast.success(t('dashboard.courses.communities.general.toasts.update_success'), { id: loadingToast })
        router.refresh()
      }
    } catch (error) {
      console.error('Failed to update community:', error)
      toast.error(t('dashboard.courses.communities.general.toasts.update_error'), { id: loadingToast })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Community Settings */}
      <div className="sm:mx-10 mx-0 bg-white rounded-xl nice-shadow">
        <Formik
          enableReinitialize
          initialValues={initialValues}
          validationSchema={validationSchema}
          onSubmit={handleSubmit}
        >
          {({ values, handleChange, errors, touched, setFieldValue, isValid, dirty }) => (
            <Form>
              <div className="flex flex-col gap-0">
                <div className="flex flex-col bg-gray-50 -space-y-1 px-5 py-3 mx-3 my-3 rounded-md">
                  <h1 className="font-bold text-xl text-gray-800">{t('dashboard.courses.communities.general.title')}</h1>
                  <h2 className="text-gray-500 text-md">
                    {t('dashboard.courses.communities.general.subtitle')}
                  </h2>
                </div>

                <div className="flex flex-col lg:flex-row lg:space-x-8 mt-0 mx-5 my-5">
                  <div className="w-full space-y-6">
                    <div className="space-y-4">
                      <div>
                        <Label htmlFor="name">
                          {t('dashboard.courses.communities.general.form.name_label')} *
                          <span className="text-gray-500 text-sm ms-2">
                            ({t('dashboard.courses.communities.general.form.characters_left', { count: 100 - (values.name?.length || 0) })})
                          </span>
                        </Label>
                        <Input
                          id="name"
                          name="name"
                          value={values.name}
                          onChange={handleChange}
                          placeholder={t('dashboard.courses.communities.general.form.name_placeholder')}
                          maxLength={100}
                        />
                        {touched.name && errors.name && (
                          <p className="text-red-500 text-sm mt-1">{errors.name}</p>
                        )}
                      </div>

                      <div>
                        <Label htmlFor="description">
                          {t('dashboard.courses.communities.general.form.description_label')}
                          <span className="text-gray-500 text-sm ms-2">
                            ({t('dashboard.courses.communities.general.form.characters_left', { count: 500 - (values.description?.length || 0) })})
                          </span>
                        </Label>
                        <Textarea
                          id="description"
                          name="description"
                          value={values.description}
                          onChange={handleChange}
                          placeholder={t('dashboard.courses.communities.general.form.description_placeholder')}
                          className="min-h-[120px]"
                          maxLength={500}
                        />
                        {touched.description && errors.description && (
                          <p className="text-red-500 text-sm mt-1">{errors.description}</p>
                        )}
                      </div>

                      <div className="flex items-center justify-between space-x-2 mt-4 bg-gray-50/50 p-4 rounded-lg nice-shadow">
                        <div className="space-y-0.5">
                          <Label className="text-base">{t('dashboard.courses.communities.general.form.public_label')}</Label>
                          <p className="text-sm text-gray-500">
                            {t('dashboard.courses.communities.general.form.public_description')}
                          </p>
                        </div>
                        <Switch
                          name="public"
                          checked={values.public}
                          onCheckedChange={(checked) => setFieldValue('public', checked)}
                        />
                      </div>

                      <div className="space-y-4 rounded-lg bg-gray-50/50 p-4 nice-shadow">
                        <div>
                          <h3 className="text-base font-semibold text-gray-800">{t('dashboard.courses.communities.general.form.area_title')}</h3>
                          <p className="text-sm text-gray-500">{t('dashboard.courses.communities.general.form.area_description')}</p>
                        </div>

                        <div className="grid gap-4 sm:grid-cols-2">
                          <div>
                            <Label htmlFor="secao">{t('dashboard.courses.communities.general.form.secao_label')}</Label>
                            <select
                              id="secao"
                              name="secao"
                              value={values.secao}
                              onChange={handleChange}
                              className="min-h-10 w-full rounded-md border border-gray-200 bg-white px-3 py-2 text-sm outline-none focus:border-gray-400"
                            >
                              <option value="">{t('dashboard.courses.communities.general.form.secao_auto')}</option>
                              {SECOES.map((s) => (
                                <option key={s} value={s}>{t(`communities.secoes.${s}`)}</option>
                              ))}
                            </select>
                          </div>

                          <div>
                            <Label htmlFor="ordem">{t('dashboard.courses.communities.general.form.ordem_label')}</Label>
                            <Input
                              id="ordem"
                              name="ordem"
                              type="number"
                              inputMode="numeric"
                              min={0}
                              max={9999}
                              step={1}
                              value={values.ordem}
                              onChange={handleChange}
                            />
                            <p className="mt-1 text-xs text-gray-500">{t('dashboard.courses.communities.general.form.ordem_hint')}</p>
                            {touched.ordem && errors.ordem && (
                              <p className="text-red-500 text-sm mt-1">{errors.ordem}</p>
                            )}
                          </div>
                        </div>

                        <div>
                          <Label htmlFor="frase">
                            {t('dashboard.courses.communities.general.form.frase_label')}
                            <span className="text-gray-500 text-sm ms-2">
                              ({t('dashboard.courses.communities.general.form.characters_left', { count: 90 - (values.frase?.length || 0) })})
                            </span>
                          </Label>
                          <Input
                            id="frase"
                            name="frase"
                            type="text"
                            value={values.frase}
                            onChange={handleChange}
                            placeholder={t('dashboard.courses.communities.general.form.frase_placeholder')}
                            maxLength={90}
                          />
                        </div>

                        <div role="group" aria-labelledby="icone-label">
                          <Label id="icone-label">{t('dashboard.courses.communities.general.form.icone_label')}</Label>
                          <div className="mt-1 flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => setFieldValue('icone', '')}
                              aria-pressed={values.icone === ''}
                              className={`min-h-10 rounded-md border px-3 text-sm ${values.icone === '' ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}
                            >
                              {t('dashboard.courses.communities.general.form.nenhum')}
                            </button>
                            {ICONES.map((nome) => {
                              const Icone = ICONES_AREA[nome]
                              const rotulo = t(`communities.icones.${nome}`)
                              return (
                                <button
                                  key={nome}
                                  type="button"
                                  onClick={() => setFieldValue('icone', nome)}
                                  aria-pressed={values.icone === nome}
                                  aria-label={rotulo}
                                  title={rotulo}
                                  className={`inline-flex h-10 w-10 items-center justify-center rounded-md border ${values.icone === nome ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}
                                >
                                  {Icone && <Icone size={18} aria-hidden="true" />}
                                </button>
                              )
                            })}
                          </div>
                        </div>

                        <div role="group" aria-labelledby="cor-label">
                          <Label id="cor-label">{t('dashboard.courses.communities.general.form.cor_label')}</Label>
                          <div className="mt-1 flex flex-wrap items-center gap-2">
                            <button
                              type="button"
                              onClick={() => setFieldValue('cor', '')}
                              aria-pressed={values.cor === ''}
                              className={`min-h-10 rounded-md border px-3 text-sm ${values.cor === '' ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}
                            >
                              {t('dashboard.courses.communities.general.form.nenhuma')}
                            </button>
                            {Object.entries(CORES).map(([chave, css]) => {
                              const rotulo = t(`communities.cores.${chave}`)
                              return (
                                <button
                                  key={chave}
                                  type="button"
                                  onClick={() => setFieldValue('cor', chave)}
                                  aria-pressed={values.cor === chave}
                                  aria-label={rotulo}
                                  title={rotulo}
                                  style={{ backgroundColor: css }}
                                  className={`h-10 w-10 rounded-full border-2 ${values.cor === chave ? 'border-gray-900 ring-2 ring-offset-2 ring-gray-900' : 'border-white shadow'}`}
                                />
                              )
                            })}
                          </div>
                        </div>

                        <div>
                          <p className="mb-1 text-xs text-gray-500">{t('dashboard.courses.communities.general.form.capa_previa')}</p>
                          <div className="aspect-video w-full max-w-xs overflow-hidden rounded-lg border border-gray-200">
                            <CapaArea nome={values.name || ' '} cor={values.cor} icone={values.icone} />
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex flex-row-reverse mt-0 mx-5 mb-5">
                  <Button
                    type="submit"
                    disabled={isSubmitting || !isValid || !dirty}
                    className="bg-black text-white hover:bg-black/90"
                  >
                    {isSubmitting ? (
                      <>
                        <Loader2 size={16} className="animate-spin me-2" />
                        {t('common.saving')}
                      </>
                    ) : (
                      t('common.save_changes')
                    )}
                  </Button>
                </div>
              </div>
            </Form>
          )}
        </Formik>
      </div>
    </div>
  )
}

export default CommunityEditGeneral
