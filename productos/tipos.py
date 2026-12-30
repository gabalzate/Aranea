"""Conservative suggestions from public operation names, independent of orientation."""

import json
import re

from django.utils.crypto import salted_hmac

from ontologia.models import TipoOperacion


def catalogo():
    return list(TipoOperacion.objects.order_by("nombre").values_list("nombre", flat=True))


def _words(text):
    return re.findall(r"\w+", text.casefold().translate(str.maketrans("áéíóúü", "aeiouu")))


# Only expand a catalog action, never drop a qualifier or stem an object noun.
_FORMS = {
    "horneado": "hornear horneo horneamos hornean hornea",
    "mezclado": "mezclar mezclo mezclamos mezclan",
    "recubrimiento": "recubrir recubro recubrimos recubren recubre",
    "secado": "secar seco secamos secan",
    "envasado": "envasar envaso envasamos envasan",
    "tostado": "tostar tuesto tostamos tuestan",
}
_ACTION = {word: name for name, forms in _FORMS.items() for word in forms.split()}


def sugerencia(paso, nombres):
    if paso.tipo:
        return None
    words = _words(paso.descripcion)
    if words and words[0] in {"yo", "se"}:
        words = words[1:]
    if not words or set(words).intersection({"no", "sin", "ni", "nunca", "tampoco"}):
        return None
    if any(word in _ACTION or word in _FORMS for word in words[1:]):
        return None
    # Anchor at the action, not a noun later in the sentence.
    canonical = [_ACTION.get(words[0], words[0]), *words[1:]]
    matches = set()
    for name in nombres:
        for label in name.split("/"):
            parts = _words(label)
            if not parts:
                continue
            if parts[0] in words[1:]:
                return None
            size = len(parts)
            if parts == words[:size] or parts == canonical[:size]:
                matches.add(name)
    if len(matches) != 1:
        return None
    nombre = matches.pop()
    payload = json.dumps([paso.version_id, paso.pk, paso.descripcion, nombre])
    token = salted_hmac("productos.tipo", payload, algorithm="sha256").hexdigest()
    return {"nombre": nombre, "token": token}
