# Proponer una conclusión para revisión humana

El redactor no aprueba ni publica. Conserva el átomo completo para que el
revisor vea los pasajes y dictámenes, incluso si no hay propuesta.

1. Llama a `proyectar(atomo, certeza)` con un átomo de `auditar` y una certeza
   explícita de `Aseveracion.Certeza`. En el piloto usa `hipotesis`. El respaldo
   directo no aumenta la certeza. Una certeza desconocida o descartada devuelve
   `None`, igual que un átomo no elegible o una referencia directa incompleta.
2. Si recibes `None`, remite el caso a revisión sin redactar. Esto incluye
   todos los cortes: el punto de «aprox. 10 minutos» podría parecer un fin
   de oración. No descartes ni vuelvas a unir las piezas automáticamente.
3. Pasa solo la ficha inmutable a `redactar(ficha)`. La propuesta conserva
   el texto literal y cada referencia directa con versión, ubicación,
   alimento, tratamiento, resultado y límites. No resume ni traduce.
4. Comprueba `verificar(ficha, propuesta)` con la ficha original de confianza,
   nunca una reconstruida desde la propuesta. Cualquier diferencia, incluso
   un espacio, devuelve `False`. La coincidencia comprueba fidelidad, no
   veracidad: revisa también los datos del auditor antes de aprobar.
