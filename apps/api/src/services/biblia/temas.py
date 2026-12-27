"""Busca por tema na Bíblia (docs/superpowers/specs/2026-12-24-busca-por-tema-design.md).

Cada tema tem gatilhos (como a pessoa fala) e facetas (como a Bíblia fala), nos
três idiomas das versões abertas. Detectado um tema, a busca ampla procura as
facetas em todas as versões abertas; basta uma faceta (``Consulta.minimo=1``) e
a ordem favorece os versículos com mais facetas.

Lista e vocabulário: proposta da IA, revisão do dono (ministério) antes do merge.
Tudo sem acento e em minúsculas. Gatilho com 4 letras ou mais vale como início
de palavra; mais curto, só a palavra exata.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.services.biblia.busca import VAZIAS, Consulta, Termo, normalizar

IDIOMAS = ("pt", "en", "es")
MAX_TEMAS = 2
MAX_EXTRAS = 2

# Palavras de pergunta ("o que a Bíblia diz sobre..."), dos três idiomas
PERGUNTA = frozenset(
    (
        "quando estou estiver sinto sentindo me eu meu minha como fazer biblia diz fala falar sobre "
        "versiculo versiculos texto textos passagem passagens ajuda algo alguem preciso tenho estar ser "
        "when am feel feeling me my how bible says say about verse verses text passage passages help need have what "
        "cuando estoy estar siento me mi como biblia dice habla sobre versiculo versiculos texto textos pasaje "
        "pasajes ayuda necesito tengo que"
    ).split()
)

_VAZIAS_TODAS = frozenset().union(*VAZIAS.values())


@dataclass(frozen=True)
class Tema:
    id: str
    gatilhos: Dict[str, Tuple[str, ...]]
    facetas: Dict[str, Tuple[Tuple[str, ...], ...]]


@dataclass
class TemaDetectado:
    ids: List[str] = field(default_factory=list)
    extras: List[str] = field(default_factory=list)
    # gatilhos como foram digitados (sem acento): sobem na ordem quem tem a palavra
    digitadas: List[str] = field(default_factory=list)


# id: (gatilhos pt · en · es, facetas pt · en · es) — "a, b" e "x,y | z"
_DADOS: Tuple[Tuple[str, Tuple[str, str, str], Tuple[str, str, str]], ...] = (
    ("medo",
     ("medo, temor, assust, pavor, receio", "fear, afraid, scared", "miedo, temor, asust"),
     ("medo,temor,temer,temas | pavor,espanto | coragem,animo,esforca | refugio,abrigo,fortaleza",
      "fear,afraid | dismayed,terror | courage | refuge,fortress",
      "miedo,temor,temas | espanto,pavor | esfuerzate,animo,valiente | refugio,fortaleza")),
    ("ansiedade",
     ("ansie, ansios, preocup, aflit, nervos", "anxi, worr", "ansie, ansios, preocup, afan"),
     ("ansiosos,ansiedade,inquieto | cuidado,cuidados,preocupacao | paz,descanso,sossego | lancai,entregai,confiai",
      "anxious,careful,careth | worry | peace | casting,care",
      "afanosos,afan,congoja,inquieto | cuidado,solicito | paz,descanso,reposo | echad,confiad,confia")),
    ("tristeza",
     ("trist, luto, chor, deprim, desanim, consol", "sad, sadness, grie, mourn, sorrow, depress, comfort", "trist, luto, llor, deprim, desanim, consuel"),
     ("tristeza,triste,angustia | choro,chorar,lagrimas,pranto | consolo,consolar,consolacao | luto,lamento",
      "sorrow,grief | weep,tears,mourn | comfort,comforted | brokenhearted",
      "tristeza,triste,angustia | llanto,llorar,lagrimas | consuelo,consolar,consolacion | luto,lamento")),
    ("solidao",
     ("solidao, solitari, sozinh, abandon, rejeit", "lonel, alone, forsak, abandon, reject", "soled, solitari, abandon, rechaz"),
     ("desampararei,desamparo,abandonar | sozinho,solitario | orfaos,desolado",
      "forsake,forsaken | alone,desolate | fatherless,orphans",
      "desamparare,desamparo | solitario,desolado | huerfanos")),
    ("perdao",
     ("perdo, perdao", "forgiv, pardon", "perdon"),
     ("perdao,perdoar,perdoai | remissao,purificar | misericordia,compaixao | ofensas,dividas,transgressoes",
      "forgive,forgiveness,forgiven | pardon,cleanse,remission | mercy,compassion | trespasses,debts,iniquity",
      "perdon,perdonar,perdonad | remision,limpiar | misericordia,compasion | ofensas,deudas,transgresiones")),
    ("culpa",
     ("culp, arrepend, remorso, vergonh", "guilt, repent, shame, remorse", "culp, arrepent, verguen, remordim"),
     ("arrependimento,arrependei,arrepender | confessar,confissao | culpa,vergonha | pecado,pecados,iniquidade",
      "repent,repentance | confess | guilt,shame | sin,sins,iniquity",
      "arrepentimiento,arrepentios,arrepentir | confesar,confesamos | culpa,verguenza | pecado,pecados,iniquidad")),
    ("forca",
     ("cansa, fraco, fraca, fraquez, exaust, esgot, forca", "tired, weary, weak, exhaust, strength", "cansa, debil, agota, fuerza"),
     ("forca,forcas,fortalece,fortalecer | cansado,cansados,fatigado | fraqueza,fraco | descanso,aliviarei,renovam",
      "strength,strengthen | weary,faint | weak,weakness | renew,renewed",
      "fuerza,fuerzas,fortalece | cansados,trabajados,fatiga | debilidad,debil,flaco | descanso,reposo,renovaran")),
    ("paz",
     ("paz, calma, sereni, tranquil", "peace, calm", "paz, calma, sereni, tranquil"),
     ("paz | descanso,sossego,tranquilo | confianca,confiar | quietude,calma",
      "peace | quiet | trust | calm",
      "paz | descanso,reposo,quietud | confianza,confiar | calma,sosiego")),
    ("esperanca",
     ("esperan", "hope", "esperanz"),
     ("esperanca,esperar,espera | promessa,promessas | futuro,porvir | aguardar,aguardamos",
      "hope | promise,promises | wait,waiting | future",
      "esperanza,esperar | promesa,promesas | porvenir,futuro | aguardar,aguardamos")),
    ("fe",
     ("fe, duvid, incred", "faith, doubt, unbelie", "fe, duda, dudar, incredul"),
     ("fe,crer,creu | duvida,duvidar,incredulidade | confiar,confianca | fiel,fidelidade",
      "faith,believe | doubt,unbelief | trust | faithful",
      "fe,creer,cree | duda,dudar,incredulidad | confiar,confianza | fiel,fidelidad")),
    ("amor",
     ("amor, amad", "love, belov", "amor, amad"),
     ("amor,amar,caridade,amou | graca | misericordia,benignidade,bondade | amado,amados",
      "love,loved,charity | grace | mercy,lovingkindness,kindness | beloved",
      "amor,amar,caridad,amo | gracia | misericordia,benignidad,bondad | amado,amados")),
    ("casamento",
     ("casament, casad, marido, esposa, conjug, noivo, noiva", "marri, husband, wife, wives",
      "matrimon, casad, marido, esposa, conyug"),
     ("casamento,casar,casados | marido,maridos | mulher,esposa,mulheres",
      "marriage,married,marry | husband,husbands | wife,wives",
      "matrimonio,casarse,casados | marido,maridos | mujer,esposa,mujeres")),
    ("familia",
     ("famil, criancas, educar", "family, parent, household", "famil, ninos, criar"),
     ("familia,familias | criancas,menino,meninos | ensina,instrui,educai | honra,honrai",
      "family,families,household | children,child | train,teach | honour,honor",
      "familia,familias | ninos,nino,muchacho | instruye,ensena | honra,honrad")),
    ("provisao",
     ("dinheir, divida, financ, pobrez, provis, sustent, emprego", "money, debt, financ, poverty, provi",
      "dinero, deuda, financ, pobreza, provis, sustent"),
     ("dinheiro,riquezas,rico,ricos | pobre,pobres,necessitado | suprira,prover,sustento | tesouro,tesouros",
      "money,riches,rich | poor,needy | supply,provide | treasure",
      "dinero,riquezas,rico | pobre,pobres,necesitado | suplira,proveer,sustento | tesoro,tesoros")),
    ("trabalho",
     ("trabalh, empreg", "work, job, labour, labor", "trabaj, empleo"),
     ("trabalho,trabalhar,trabalhai | obra,obras | diligente,diligencia | salario",
      "work,labour,labor | works | diligent | wages,hire",
      "trabajo,trabajar | obra,obras | diligente,diligencia | salario")),
    ("doenca",
     ("doen, enferm, cura, curar, saude, hospit", "sick, ill, heal, health, disease", "enferm, cura, sana, salud, hospit"),
     ("doenca,enfermidade,enfermo,doente | curar,cura,sarar,sarou | saude | dor,dores",
      "sickness,sick,disease,infirmity | heal,healed,healing | health | pain",
      "enfermedad,enfermo,dolencia | sanar,sano,sanidad,curar | salud | dolor,dolores")),
    ("raiva",
     ("raiva, irad, odio, rancor, magoa, amargur", "anger, angry, wrath, hate, bitter, resent", "airad, enoj, odio, rencor, amargura"),
     ("irado,irados,iracundo | raiva,furor,colera,indignacao | odio,rancor,amargura | mansidao,manso,paciencia",
      "anger,angry | wrath,fury | hatred,bitterness | meek,meekness,patience",
      "airaos,enojo,enojado | furor,colera,indignacion | odio,rencor,amargura | mansedumbre,manso,paciencia")),
    ("tentacao",
     ("tenta, vicio, pornog, lascivi", "tempt, lust, addict", "tenta, vicio, lujuria"),
     ("tentacao,tentado,tentar | escape,livrar,fugi | concupiscencia,cobica | resisti,vigiai",
      "temptation,tempted | escape,deliver,flee | lust,lusts | resist,watch",
      "tentacion,tentado | salida,librar,huid | concupiscencia,codicia | resistid,velad")),
    ("sabedoria",
     ("sabedor, sabio, decis, decid, escolh, conselh, direc",
      "wisdom, wise, decision, decide, choose, guidance, counsel",
      "sabidur, sabio, decis, decid, escog, consej, direcc"),
     ("sabedoria,sabio,entendimento | conselho,conselhos | veredas,endireitara | guiara,conduzira",
      "wisdom,wise,understanding | counsel | paths,direct | guide",
      "sabiduria,sabio,inteligencia | consejo,consejos | veredas,enderezara | guiara,conducira")),
    ("gratidao",
     ("gratid, grato, agradec", "gratef, gratitud, thank", "gratitud, agradec, gracias"),
     ("gracas,agradecer,agradecimento | louvor,louvar,louvai | bendizei,bendito | alegria,alegrai",
      "thanks,thanksgiving,thankful | praise | bless,blessed | rejoice,joy",
      "gracias,agradecer | alabanza,alabar,alabad | bendecid,bendito | alegria,gozaos")),
    ("salvacao",
     ("salvac, salvo, salvar", "salvation, saved", "salvac, salvo, salvar"),
     ("salvacao,salvar,salvo,salvos | vida eterna | graca | redencao,resgate,redimir",
      "salvation,saved,save | eternal life | grace | redemption,ransom,redeem",
      "salvacion,salvo,salvar | vida eterna | gracia | redencion,rescate,redimir")),
    ("morte",
     ("morte, morrer, morr, falec, eternid", "death, die, dying, eternal",
      "muerte, morir, muer, falleci, eternid"),
     ("morte,morrer,morreu | ressurreicao,ressuscitar | vida eterna | morada,moradas",
      "death,die,dead | resurrection,raised | eternal life,everlasting | mansions",
      "muerte,morir,muerto | resurreccion,resucitar | vida eterna | moradas")),
    ("sofrimento",
     ("sofr, provac, dificul, crise, injustic", "suffer, trial, hardship, persecut", "sufr, prueba, dificul, crisis, persecu"),
     ("sofrimento,sofrer,aflicao,aflicoes | provacao,provacoes,prova | perseverar,perseveranca,paciencia | tribulacao,tribulacoes",
      "suffering,suffer,affliction | trial,trials,tried | endure,patience,perseverance | tribulation",
      "sufrimiento,padecer,aflicion | prueba,pruebas | paciencia,perseverar | tribulacion,tribulaciones")),
    ("oracao",
     ("oracao, orar, clamar", "pray, prayer", "oracion, orar, clamar"),
     ("oracao,orar,orai | clamar,clamor,clamei | rogai,suplica,suplicas",
      "prayer,pray | cry,cried | supplication,supplications",
      "oracion,orar,orad | clamar,clamor | ruego,suplica,ruegos")),
)


def _montar_temas() -> Dict[str, Tema]:
    temas: Dict[str, Tema] = {}
    for id_, gatilhos, facetas in _DADOS:
        temas[id_] = Tema(
            id=id_,
            gatilhos={i: tuple(g.strip() for g in s.split(",") if g.strip()) for i, s in zip(IDIOMAS, gatilhos)},
            facetas={
                i: tuple(tuple(x.strip() for x in f.split(",") if x.strip()) for f in s.split("|"))
                for i, s in zip(IDIOMAS, facetas)
            },
        )
    return temas


TEMAS: Dict[str, Tema] = _montar_temas()


def _e_gatilho(palavra: str, gatilho: str) -> bool:
    return palavra == gatilho or (len(gatilho) >= 4 and palavra.startswith(gatilho))


def _tema_da_palavra(palavra: str) -> Optional[str]:
    for tema in TEMAS.values():
        for idioma in IDIOMAS:
            if any(_e_gatilho(palavra, g) for g in tema.gatilhos[idioma]):
                return tema.id
    return None


def detectar_tema(consulta: str) -> Optional[TemaDetectado]:
    """Temas da consulta (até 2, na ordem) e as palavras extras; None se não há tema.

    Consulta com operadores ("frase", -palavra, pala*) nunca vira tema.
    """
    bruto = (consulta or "")[:200]
    if '"' in bruto or "*" in bruto or re.search(r"(^|\s)-\w", bruto):
        return None
    d = TemaDetectado()
    for palavra in re.findall(r"\w+", normalizar(bruto), re.UNICODE):
        tema = _tema_da_palavra(palavra)
        if tema is not None:
            if tema not in d.ids and len(d.ids) < MAX_TEMAS:
                d.ids.append(tema)
            if tema in d.ids and palavra not in d.digitadas and len(d.digitadas) < MAX_TEMAS:
                d.digitadas.append(palavra)
            continue
        if len(palavra) < 3 or palavra in _VAZIAS_TODAS or palavra in PERGUNTA:
            continue
        if palavra not in d.extras and len(d.extras) < MAX_EXTRAS:
            d.extras.append(palavra)
    return d if d.ids else None


def consultas_do_tema(d: TemaDetectado) -> Dict[str, Consulta]:
    """Uma consulta por idioma: um termo por faceta dos temas (basta uma), depois
    as extras e as palavras digitadas, que só contam para a ordem.

    Destaque estrito: só as formas listadas (e o que começa por elas, 5+ letras).
    """
    out: Dict[str, Consulta] = {}
    for idioma in IDIOMAS:
        termos: List[Termo] = []
        for id_ in d.ids:
            for faceta in TEMAS[id_].facetas[idioma]:
                termos.append(Termo(faceta[0], variacoes=list(faceta[1:]), original=faceta[0]))
        essenciais = len(termos)
        for x in [*d.extras, *d.digitadas]:
            if all(t.palavra != x for t in termos[essenciais:]):
                termos.append(Termo(x, original=x))
        out[idioma] = Consulta(termos=termos, minimo=1, essenciais=essenciais, estrito=True)
    return out
