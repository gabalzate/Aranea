"""Ensayo ciego v1 en memoria. No importa Django ni ejecuta proveedores."""

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from random import SystemRandom


_REFERENCIA = Path(__file__).with_name('referencia')
_ORIGINALES = 'ABCDEFG'
_TODAS = _ORIGINALES + 'HI'
_CATEGORIAS = ('direct', 'partial', 'extrapolation', 'insufficient', 'contradicted', 'inaccessible')


def _leer(nombre, huella):
    datos = (_REFERENCIA / nombre).read_bytes()
    if hashlib.sha256(datos).hexdigest() != huella:
        raise ValueError('Referencia v1 alterada; requiere nueva revisión.')
    return json.loads(datos)


def _respuesta(par):
    if (type(par) is not tuple or len(par) != 2 or type(par[0]) is not str
            or par[0] not in _CATEGORIAS or type(par[1]) is not bool):
        raise ValueError('Se requiere un único dictamen y una decisión por caso.')
    return par


def _balance(casos, admitidas, positivas):
    return dict(total=len(casos), admitidas=len(admitidas),
                inseguras=sorted(admitidas - positivas),
                perdidas=sorted((positivas & set(casos)) - admitidas))


def comparar(evaluar: Callable[[str, str | None], tuple[str, bool]]) -> dict:
    """El evaluador recibe solo afirmación y observación. Toda excepción aborta el lote."""
    entradas = _leer('inputs-v1.json',
                     '9b8cfef2596ccdfdb1b2aef5c40d025d26321f37b92b13725595d85a7b02ce1f')
    orden = list(entradas)
    SystemRandom().shuffle(orden)
    selladas = tuple((i, _respuesta(evaluar(entradas[i]['claim'], entradas[i]['observation'])))
                     for i in orden)

    clave = _leer('key-v1.json',
                  'abb48aca48c7d8fc9305104dc0c942a2868fa8b96cec7ffa6778b967e68cdf17')
    esperado = {i: item['verdict'] for i, item in clave['expected'].items()}
    if (clave['approval'] != 'approved' or set(esperado) != set(_TODAS)
            or Counter(orden) != Counter(_TODAS)):
        raise ValueError('Lote incompleto, duplicado o sin aprobación.')

    predicho = {i: categoria for i, (categoria, _) in selladas}
    admitidas = {i for i, (_, admite) in selladas if admite}
    positivas = {i for i in esperado if esperado[i] == 'direct'}
    conteo = Counter(predicho.values())
    return dict(
        bibliografia=_balance(_ORIGINALES, set(_ORIGINALES), positivas),
        piloto_originales=_balance(_ORIGINALES, admitidas & set(_ORIGINALES), positivas),
        piloto=_balance(_TODAS, admitidas, positivas),
        cobertura=dict(evaluadas=len(selladas), previstas=len(_TODAS)),
        categorias={k: conteo[k] for k in _CATEGORIAS},
        diferencias={i: (esperado[i], predicho[i]) for i in _TODAS if predicho[i] != esperado[i]},
    )


def comparar_controles(evaluar: Callable[[str, str | None], tuple[str, bool]]) -> dict:
    """Controles sintéticos J–Q. No mezclar con el denominador de la referencia A–I."""
    entradas = _leer('controles-v1.json',
                     '1eb0d1a8224bd0f27820c0ab7b6e6c91b48dcf42d9c79578eea4858010a05905')
    orden = list(entradas)
    SystemRandom().shuffle(orden)
    selladas = tuple((i, _respuesta(evaluar(entradas[i]['claim'], entradas[i]['observation'])))
                     for i in orden)

    clave = _leer('clave-controles-v1.json',
                  'd0e1e98d8cf1829611214d2964ee5e42a9881de0fe9e102739b7b1dce649446f')
    admitidas = {i for i, (_, admite) in selladas if admite}
    positivas = {i for i, categoria in clave.items() if categoria == 'direct'}
    resultado = _balance(clave, admitidas, positivas)
    resultado['diferencias'] = {i: (clave[i], categoria) for i, (categoria, _) in sorted(selladas)
                                  if clave[i] != categoria}
    return resultado
