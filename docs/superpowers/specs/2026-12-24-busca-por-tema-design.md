# Busca por tema na Bíblia — desenho

Pedido do dono (24/12): a busca da Bíblia deve entender o que a pessoa procura,
"inclusive o contexto da Escritura sem ser as palavras exatas", como a busca da
YouVersion. O dono pediu para seguir direto com a proposta (sem rodada de perguntas).
Referência é a forma de usar, não o visual nem o código de terceiros: nada de
engenharia reversa; visual próprio.

## Intenção

O estudante escreve como fala — "quando estou com medo", "o que a Bíblia diz
sobre ansiedade", "versículos de consolo" — e recebe as passagens que tratam do
assunto, mesmo sem as palavras que digitou. Hoje a busca exige parte das palavras
(60%); "quando estou com medo" procura "quando", "estou" e "medo" e não acha
Isaías 41:10 ("Não temas...").

## Abordagens consideradas

1. **Busca por tema (escolhida, etapa 1).** Um dicionário de temas pastorais nos
   três idiomas das versões abertas. Cada tema tem gatilhos (como a pessoa fala) e
   facetas (como a Bíblia fala). Detectado um tema, a busca procura as facetas em
   todas as versões abertas e ordena pelo número de facetas presentes. Sem
   dependência nova, sem IA, sem licença nova, sem custo por busca; roda no mesmo
   SQL da busca ampla. Limite: só entende os temas do dicionário, e uma palavra
   pode ter outro sentido ("temor do Senhor" aparece em "medo").
2. **Busca por sentido com IA (etapa 2, fora desta rodada).** Vetores de sentido
   ("embeddings") de cada versículo, guardados no banco (extensão pgvector), e o
   vetor da consulta calculado a cada busca. Entende qualquer pergunta. Exige
   OK do dono: dependência nova (modelo local no servidor ou API paga), extensão
   nova no PostgreSQL, chave fora do repositório, custo e envio da consulta a um
   terceiro se for API.
3. **Índices abertos de temas e referências cruzadas** (conjuntos públicos
   mantidos por terceiros). Descartada nesta rodada: baixar dados de terceiros e
   aceitar a licença deles é decisão do dono.

## Regras (etapa 1)

- **Onde vale:** só na busca ampla (`escopo=todas`, o padrão). `escopo=versao`
  e as versões licenciadas seguem como hoje, sem detecção de tema.
- **Quando liga:** a consulta não tem operadores (`"frase"`, `-palavra`,
  `pala*`) e alguma palavra dela é gatilho de um tema, em qualquer dos três
  idiomas. Gatilho com 4 letras ou mais vale como início de palavra
  ("ansie" pega "ansiedade", "ansioso"); mais curto, só a palavra exata.
  Comparação sem acento e em minúsculas.
- **Até dois temas**, na ordem em que aparecem na consulta.
- **Palavras extras:** as que não são gatilho, nem palavra vazia de algum idioma,
  nem palavra de pergunta (`PERGUNTA`, abaixo), com 3 letras ou mais, entram como
  termos opcionais (no máximo 2): sobem na ordem os versículos que as têm.
- **Palavras digitadas:** os gatilhos como foram escritos também entram como termos
  opcionais: "amor" põe 1 Co 13 antes de um versículo só com "bondade".
- **Consulta de tema:** em cada idioma, um termo por faceta (a primeira palavra é
  o termo, as demais são as variações) mais as extras e as digitadas; precisa de
  **uma faceta** (`essenciais`); extras e digitadas só contam para a ordem.
  Faceta com duas palavras ("vida eterna") exige as duas.
- **Ordem:** a da busca ampla (mais facetas, depois relevância); `ordem=canonica`
  e os filtros de testamento e livro valem igual.
- **Escape:** `exato=true` desliga o tema (a busca ampla de hoje). A resposta diz
  o tema detectado (`tema`, lista de ids) e se foi aplicado (`por_tema`).
- **Na tela** (`/biblia/buscar`): com `por_tema`, uma linha "Buscando pelo tema:
  Medo · Buscar só as palavras"; com tema detectado e `exato`, "Buscar pelo tema:
  Medo". Na URL, `x=1` é o modo exato. Com tema aplicado, o "n de total palavras"
  de cada resultado não aparece (`palavras` e `total_palavras` nulos).
- O destaque marca só as formas das facetas (e o que começa por elas, com 5+ letras),
  sem a raiz curta da busca comum ("thought" não marca "thou").

`PERGUNTA` (sem acento): pt `quando estou estiver sinto sentindo me eu meu minha
como fazer biblia diz fala falar sobre versiculo versiculos texto textos passagem
passagens ajuda algo alguem preciso tenho estar ser`; en `when am feel feeling me my
how bible says say about verse verses text passage passages help need have what`;
es `cuando estoy estar siento me mi como biblia dice habla sobre versiculo versiculos
texto textos pasaje pasajes ayuda necesito tengo que`.

## Temas (proposto [DONO] — revisar antes do merge)

Lista e vocabulário são proposta da IA: o dono revisa (ministério). Palavras sem
acento; gatilhos por idioma; facetas separadas por `|`, variações por `,`.

| id | nome pt / en / es / ar | gatilhos pt · en · es | facetas pt · en · es |
|---|---|---|---|
| medo | Medo / Fear / Miedo / الخوف | medo, temor, assust, pavor, receio · fear, afraid, scared · miedo, temor, asust | medo,temor,temer,temas \| pavor,espanto \| coragem,animo,esforca \| refugio,abrigo,fortaleza · fear,afraid \| dismayed,terror \| courage \| refuge,fortress · miedo,temor,temas \| espanto,pavor \| esfuerzate,animo,valiente \| refugio,fortaleza |
| ansiedade | Ansiedade / Anxiety / Ansiedad / القلق | ansie, ansios, preocup, aflit, nervos · anxi, worr · ansie, ansios, preocup, afan | ansiosos,ansiedade,inquieto \| cuidado,cuidados,preocupacao \| paz,descanso,sossego \| lancai,entregai,confiai · anxious,careful,careth \| worry \| peace \| casting,care · afanosos,afan,congoja,inquieto \| cuidado,solicito \| paz,descanso,reposo \| echad,confiad,confia |
| tristeza | Tristeza e luto / Grief / Tristeza y luto / الحزن | trist, luto, chor, deprim, desanim, consol · sad, sadness, grie, mourn, sorrow, depress, comfort · trist, luto, llor, deprim, desanim, consuel | tristeza,triste,angustia \| choro,chorar,lagrimas,pranto \| consolo,consolar,consolacao \| luto,lamento · sorrow,grief \| weep,tears,mourn \| comfort,comforted \| brokenhearted · tristeza,triste,angustia \| llanto,llorar,lagrimas \| consuelo,consolar,consolacion \| luto,lamento |
| solidao | Solidão / Loneliness / Soledad / الوحدة | solidao, solitari, sozinh, abandon, rejeit · lonel, alone, forsak, abandon, reject · soled, solitari, abandon, rechaz | desampararei,desamparo,abandonar \| sozinho,solitario \| orfaos,desolado · forsake,forsaken \| alone,desolate \| fatherless,orphans · desamparare,desamparo \| solitario,desolado \| huerfanos |
| perdao | Perdão / Forgiveness / Perdón / الغفران | perdo, perdao · forgiv, pardon · perdon | perdao,perdoar,perdoai \| remissao,purificar \| misericordia,compaixao \| ofensas,dividas,transgressoes · forgive,forgiveness,forgiven \| pardon,cleanse,remission \| mercy,compassion \| trespasses,debts,iniquity · perdon,perdonar,perdonad \| remision,limpiar \| misericordia,compasion \| ofensas,deudas,transgresiones |
| culpa | Culpa e arrependimento / Guilt and repentance / Culpa y arrepentimiento / الذنب والتوبة | culp, arrepend, remorso, vergonh · guilt, repent, shame, remorse · culp, arrepent, verguen, remordim | arrependimento,arrependei,arrepender \| confessar,confissao \| culpa,vergonha \| pecado,pecados,iniquidade · repent,repentance \| confess \| guilt,shame \| sin,sins,iniquity · arrepentimiento,arrepentios,arrepentir \| confesar,confesamos \| culpa,verguenza \| pecado,pecados,iniquidad |
| forca | Força e cansaço / Strength / Fuerza / القوة | cansa, fraco, fraca, fraquez, exaust, esgot, forca · tired, weary, weak, exhaust, strength · cansa, debil, agota, fuerza | forca,forcas,fortalece,fortalecer \| cansado,cansados,fatigado \| fraqueza,fraco \| descanso,aliviarei,renovam · strength,strengthen \| weary,faint \| weak,weakness \| renew,renewed · fuerza,fuerzas,fortalece \| cansados,trabajados,fatiga \| debilidad,debil,flaco \| descanso,reposo,renovaran |
| paz | Paz / Peace / Paz / السلام | paz, calma, sereni, tranquil · peace, calm · paz, calma, sereni, tranquil | paz \| descanso,sossego,tranquilo \| confianca,confiar \| quietude,calma · peace \| quiet \| trust \| calm · paz \| descanso,reposo,quietud \| confianza,confiar \| calma,sosiego |
| esperanca | Esperança / Hope / Esperanza / الرجاء | esperan · hope · esperanz | esperanca,esperar,espera \| promessa,promessas \| futuro,porvir \| aguardar,aguardamos · hope \| promise,promises \| wait,waiting \| future · esperanza,esperar \| promesa,promesas \| porvenir,futuro \| aguardar,aguardamos |
| fe | Fé e dúvida / Faith and doubt / Fe y duda / الإيمان والشك | fe, duvid, incred · faith, doubt, unbelie · fe, duda, dudar, incredul | fe,crer,creu \| duvida,duvidar,incredulidade \| confiar,confianca \| fiel,fidelidade · faith,believe \| doubt,unbelief \| trust \| faithful · fe,creer,cree \| duda,dudar,incredulidad \| confiar,confianza \| fiel,fidelidad |
| amor | Amor / Love / Amor / المحبة | amor, amad · love, belov · amor, amad | amor,amar,caridade,amou \| graca \| misericordia,benignidade,bondade \| amado,amados · love,loved,charity \| grace \| mercy,lovingkindness,kindness \| beloved · amor,amar,caridad,amo \| gracia \| misericordia,benignidad,bondad \| amado,amados |
| casamento | Casamento / Marriage / Matrimonio / الزواج | casament, casad, marido, esposa, conjug, noivo, noiva · marri, husband, wife, wives · matrimon, casad, marido, esposa, conyug | casamento,casar,casados \| marido,maridos \| mulher,esposa,mulheres · marriage,married,marry \| husband,husbands \| wife,wives · matrimonio,casarse,casados \| marido,maridos \| mujer,esposa,mujeres |
| familia | Família e filhos / Family / Familia / العائلة | famil, criancas, educar · family, parent, household · famil, ninos, criar | familia,familias \| criancas,menino,meninos \| ensina,instrui,educai \| honra,honrai · family,families,household \| children,child \| train,teach \| honour,honor · familia,familias \| ninos,nino,muchacho \| instruye,ensena \| honra,honrad |
| provisao | Dinheiro e provisão / Money and provision / Dinero y provisión / المال والرزق | dinheir, divida, financ, pobrez, provis, sustent, emprego · money, debt, financ, poverty, provi · dinero, deuda, financ, pobreza, provis, sustent | dinheiro,riquezas,rico,ricos \| pobre,pobres,necessitado \| suprira,prover,sustento \| tesouro,tesouros · money,riches,rich \| poor,needy \| supply,provide \| treasure · dinero,riquezas,rico \| pobre,pobres,necesitado \| suplira,proveer,sustento \| tesoro,tesoros |
| trabalho | Trabalho / Work / Trabajo / العمل | trabalh, empreg · work, job, labour, labor · trabaj, empleo | trabalho,trabalhar,trabalhai \| obra,obras \| diligente,diligencia \| salario · work,labour,labor \| works \| diligent \| wages,hire · trabajo,trabajar \| obra,obras \| diligente,diligencia \| salario |
| doenca | Doença e cura / Illness and healing / Enfermedad y sanidad / المرض والشفاء | doen, enferm, cura, curar, saude, hospit · sick, ill, heal, health, disease · enferm, cura, sana, salud, hospit | doenca,enfermidade,enfermo,doente \| curar,cura,sarar,sarou \| saude \| dor,dores · sickness,sick,disease,infirmity \| heal,healed,healing \| health \| pain · enfermedad,enfermo,dolencia \| sanar,sano,sanidad,curar \| salud \| dolor,dolores |
| raiva | Raiva / Anger / Ira / الغضب | raiva, irad, odio, rancor, magoa, amargur · anger, angry, wrath, hate, bitter, resent · airad, enoj, odio, rencor, amargura | irado,irados,iracundo \| raiva,furor,colera,indignacao \| odio,rancor,amargura \| mansidao,manso,paciencia · anger,angry \| wrath,fury \| hatred,bitterness \| meek,meekness,patience · airaos,enojo,enojado \| furor,colera,indignacion \| odio,rencor,amargura \| mansedumbre,manso,paciencia |
| tentacao | Tentação / Temptation / Tentación / التجربة | tenta, vicio, pornog, lascivi · tempt, lust, addict · tenta, vicio, lujuria | tentacao,tentado,tentar \| escape,livrar,fugi \| concupiscencia,cobica \| resisti,vigiai · temptation,tempted \| escape,deliver,flee \| lust,lusts \| resist,watch · tentacion,tentado \| salida,librar,huid \| concupiscencia,codicia \| resistid,velad |
| sabedoria | Sabedoria e decisões / Wisdom and decisions / Sabiduría y decisiones / الحكمة والقرارات | sabedor, sabio, decis, decid, escolh, conselh, direc · wisdom, wise, decision, decide, choose, guidance, counsel · sabidur, sabio, decis, decid, escog, consej, direcc | sabedoria,sabio,entendimento \| conselho,conselhos \| veredas,endireitara \| guiara,conduzira · wisdom,wise,understanding \| counsel \| paths,direct \| guide · sabiduria,sabio,inteligencia \| consejo,consejos \| veredas,enderezara \| guiara,conducira |
| gratidao | Gratidão / Gratitude / Gratitud / الشكر | gratid, grato, agradec · gratef, gratitud, thank · gratitud, agradec, gracias | gracas,agradecer,agradecimento \| louvor,louvar,louvai \| bendizei,bendito \| alegria,alegrai · thanks,thanksgiving,thankful \| praise \| bless,blessed \| rejoice,joy · gracias,agradecer \| alabanza,alabar,alabad \| bendecid,bendito \| alegria,gozaos |
| salvacao | Salvação / Salvation / Salvación / الخلاص | salvac, salvo, salvar · salvation, saved · salvac, salvo, salvar | salvacao,salvar,salvo,salvos \| vida eterna \| graca \| redencao,resgate,redimir · salvation,saved,save \| eternal life \| grace \| redemption,ransom,redeem · salvacion,salvo,salvar \| vida eterna \| gracia \| redencion,rescate,redimir |
| morte | Morte e vida eterna / Death and eternal life / Muerte y vida eterna / الموت والحياة الأبدية | morte, morrer, morr, falec, eternid · death, die, dying, eternal · muerte, morir, muer, falleci, eternid | morte,morrer,morreu \| ressurreicao,ressuscitar \| vida eterna \| morada,moradas · death,die,dead \| resurrection,raised \| eternal life,everlasting \| mansions · muerte,morir,muerto \| resurreccion,resucitar \| vida eterna \| moradas |
| sofrimento | Sofrimento e provações / Suffering and trials / Sufrimiento y pruebas / الألم والتجارب | sofr, provac, dificul, crise, injustic · suffer, trial, hardship, persecut · sufr, prueba, dificul, crisis, persecu | sofrimento,sofrer,aflicao,aflicoes \| provacao,provacoes,prova \| perseverar,perseveranca,paciencia \| tribulacao,tribulacoes · suffering,suffer,affliction \| trial,trials,tried \| endure,patience,perseverance \| tribulation · sufrimiento,padecer,aflicion \| prueba,pruebas \| paciencia,perseverar \| tribulacion,tribulaciones |
| oracao | Oração / Prayer / Oración / الصلاة | oracao, orar, clamar · pray, prayer · oracion, orar, clamar | oracao,orar,orai \| clamar,clamor,clamei \| rogai,suplica,suplicas · prayer,pray \| cry,cried \| supplication,supplications · oracion,orar,orad \| clamar,clamor \| ruego,suplica,ruegos |

## Não entra

- Etapa 2 (IA, vetores de sentido): proposta separada, com OK do dono.
- Texto das versões licenciadas nos resultados (hoje a NVI mostra o texto da
  BLIVRE): buscar no provedor o texto dos versículos da página gasta cota e
  depende da licença permitir exibir em busca — decisão do dono [DONO].
- Temas na busca de uma versão só e na busca das licenciadas.
- Versículos-âncora escolhidos à mão por tema (curadoria ministerial).

## Para o construtor

Dados dos temas num módulo próprio (`services/biblia/temas.py`); a regra de
quantas palavras bastam passa a vir da consulta (`minimo`), sem mudar a busca
ampla comum. Nada do texto do usuário entra no SQL fora dos parâmetros.
