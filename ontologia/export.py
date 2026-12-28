"""Export the active dynamic ontology as a lightweight OWL/SKOS graph."""

from dataclasses import dataclass
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from .models import Concepto, Relacion, VersionOntologia

BASE_URI = "https://datoscol.co/aranea/ontologia#"
ONTOLOGY_URI = URIRef("https://datoscol.co/aranea/ontologia")
ARANEA = Namespace(BASE_URI)


@dataclass(frozen=True)
class OntologyExport:
    """The RDF graph and source metadata for one active ontology snapshot."""

    graph: Graph
    version: VersionOntologia
    concept_count: int


def concept_uri(concept):
    """Return the stable public URI for a stored concept."""
    return URIRef(f"{BASE_URI}concepto-{concept.pk}")


def _external_uri(source, value):
    """Translate a stored external identifier into its canonical web URI."""
    identifier = value.strip()
    if not identifier:
        return None
    if identifier.startswith(("https://", "http://")):
        return URIRef(identifier)

    if source in {"CHEBI", "FOODON", "PO2"}:
        upper_identifier = identifier.upper()
        for separator in (":", "_"):
            prefix = f"{source}{separator}"
            if upper_identifier.startswith(prefix):
                identifier = identifier[len(prefix) :]
                break
        return URIRef(
            "http://purl.obolibrary.org/obo/"
            f"{source}_{quote(identifier, safe='')}"
        )

    upper_identifier = identifier.upper()
    prefix = f"{source}:"
    if upper_identifier.startswith(prefix):
        identifier = identifier[len(prefix) :]
    if source == "UNIPROT":
        return URIRef(
            "https://purl.uniprot.org/uniprot/" f"{quote(identifier, safe='')}"
        )
    if source == "PDB":
        return URIRef(
            "https://www.rcsb.org/structure/"
            f"{quote(identifier.upper(), safe='')}"
        )
    raise ValueError(f"Unsupported external identifier source: {source}")


def _add_external_identifiers(graph, resource, concept):
    """Add equivalence links for concepts and a reference link for PDB."""
    external_sources = (
        ("chebi_id", "CHEBI", SKOS.exactMatch),
        ("foodon_id", "FOODON", SKOS.exactMatch),
        ("po2_id", "PO2", SKOS.exactMatch),
        ("uniprot_id", "UNIPROT", SKOS.exactMatch),
        ("pdb_id", "PDB", RDFS.seeAlso),
    )
    for field_name, source, predicate in external_sources:
        target = _external_uri(source, getattr(concept, field_name))
        if target is not None:
            graph.add((resource, predicate, target))


def build_ontology_export():
    """Build an OWL/SKOS graph from the active version and active concepts."""
    version = (
        VersionOntologia.objects.filter(estado=VersionOntologia.Estado.ACTIVA)
        .order_by("-numero")
        .first()
    )
    if version is None:
        raise VersionOntologia.DoesNotExist("No active ontology version exists.")

    concepts = list(
        Concepto.objects.filter(
            version=version,
            estado=Concepto.Estado.ACTIVO,
        )
        .select_related("padre")
        .prefetch_related("sinonimos")
        .order_by("pk")
    )
    concept_ids = {concept.pk for concept in concepts}
    relations = (
        Relacion.objects.filter(
            version=version,
            concepto_origen_id__in=concept_ids,
            concepto_destino_id__in=concept_ids,
        )
        .select_related("concepto_origen", "concepto_destino")
        .order_by("pk")
    )

    graph = Graph()
    graph.bind("aranea", ARANEA)
    graph.bind("owl", OWL)
    graph.bind("rdfs", RDFS)
    graph.bind("skos", SKOS)
    graph.add((ONTOLOGY_URI, RDF.type, OWL.Ontology))
    graph.add(
        (
            ONTOLOGY_URI,
            RDFS.label,
            Literal(f"Ontología ARANEA, versión {version.numero}", lang="es"),
        )
    )
    graph.add((ONTOLOGY_URI, OWL.versionInfo, Literal(str(version.numero))))

    resources = {concept.pk: concept_uri(concept) for concept in concepts}
    for concept in concepts:
        resource = resources[concept.pk]
        graph.add((resource, RDF.type, SKOS.Concept))
        graph.add((resource, RDF.type, OWL.Class))
        graph.add((resource, SKOS.prefLabel, Literal(concept.nombre, lang="es")))
        graph.add((resource, RDFS.label, Literal(concept.nombre, lang="es")))
        graph.add(
            (
                resource,
                RDFS.comment,
                Literal(f"Tipo de concepto: {concept.tipo}.", lang="es"),
            )
        )
        if concept.nombre_canonico_en:
            graph.add(
                (
                    resource,
                    SKOS.altLabel,
                    Literal(concept.nombre_canonico_en, lang="en"),
                )
            )
        synonyms = sorted(concept.sinonimos.all(), key=lambda synonym: synonym.pk)
        for synonym in synonyms:
            graph.add(
                (
                    resource,
                    SKOS.altLabel,
                    Literal(synonym.termino, lang=synonym.idioma or None),
                )
            )
        if concept.padre_id in concept_ids:
            parent_resource = resources[concept.padre_id]
            graph.add((resource, SKOS.broader, parent_resource))
            graph.add((resource, RDFS.subClassOf, parent_resource))
        _add_external_identifiers(graph, resource, concept)

    for relation in relations:
        origin = resources[relation.concepto_origen_id]
        destination = resources[relation.concepto_destino_id]
        graph.add((origin, SKOS.related, destination))
        graph.add(
            (
                origin,
                RDFS.comment,
                Literal(
                    f"Relación «{relation.tipo}» con "
                    f"{relation.concepto_destino.nombre}.",
                    lang="es",
                ),
            )
        )

    return OntologyExport(
        graph=graph,
        version=version,
        concept_count=len(concepts),
    )
