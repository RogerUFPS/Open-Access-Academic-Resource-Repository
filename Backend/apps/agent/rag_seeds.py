"""Carga inicial idempotente: solo crea borradores, nunca aprueba ni corrige."""
from django.db import transaction

from apps.journal.models import SharedJournalAcademicProgram, SharedJournalPlatform
from apps.catalog.models import SharedAcademicProgramKnowledgeArea
from .rag_dependencies import DependencySnapshot, capture_dependencies, digest
from .rag_models import RagDependency, RagExample, RagRevision, RagReviewEvent


GENERAL_SEEDS = (
    ("rag-general-clarify-v1", "clarification", "Necesito investigar modelos.",
     {"pregunta": "¿Qué tipo de modelos deseas estudiar y con qué propósito?"},
     "Pedir objeto y propósito cuando los sentidos incompatibles impiden buscar. No inventar una disciplina."),
    ("rag-general-abstain-v1", "abstention", "Dame una receta de arroz con pollo.",
     {"mensaje": "Puedo ayudarte a orientar búsquedas de literatura académica. ¿Qué tema deseas investigar?"},
     "Redirigir solicitudes ajenas al alcance sin inventar programas o revistas."),
    ("rag-general-original-term-v1", "recommendation", "Investigo fermentación microbiana.",
     {"criterio": "Si no se puede validar un equivalente, conservar fermentación microbiana."},
     "No añadir especies, sustratos o técnicas específicos para completar una cadena. La falta de un equivalente seguro no exige preguntar por sinónimos."),
)
CATALOG_SOURCE = "catalog-program-clarification-v1"

MAP_SEEDS = (
    ("salud-dolor-lumbar", "Busco información sobre el dolor lumbar en fisioterapeutas.", (
        ("objeto", "dolor lumbar", "lumbalgia", "low back pain"),
        ("poblacion", "fisioterapeutas", "terapeutas físicos", "physical therapists"),
    )),
    ("salud-asma", "¿Qué estudios hay sobre asma infantil y exposición al humo de tabaco?", (
        ("objeto", "asma infantil", "asma pediátrica", "childhood asthma"),
        ("contexto", "exposición al humo de tabaco", "exposición al humo del tabaco", "tobacco smoke exposure"),
    )),
    ("salud-audicion", "Me interesa la pérdida auditiva en trabajadores de fábricas.", (
        ("objeto", "pérdida auditiva", "hipoacusia", "hearing loss"),
        ("poblacion", "trabajadores de fábricas", "obreros de fábrica", "factory workers"),
    )),
    ("salud-rehabilitacion", "Busco rehabilitación pulmonar para pacientes con EPOC.", (
        ("metodo", "rehabilitación pulmonar", "rehabilitación respiratoria", "pulmonary rehabilitation"),
        ("poblacion", "pacientes con EPOC", "pacientes con enfermedad pulmonar obstructiva crónica", "patients with COPD"),
    )),
    ("salud-embarazo", "Busco estudios de anemia ferropénica en mujeres embarazadas.", (
        ("objeto", "anemia ferropénica", "anemia por deficiencia de hierro", "iron deficiency anemia"),
        ("poblacion", "mujeres embarazadas", "gestantes", "pregnant women"),
    )),
    ("ingenieria-fugas", "Quiero literatura sobre detección de fugas en redes de agua.", (
        ("metodo", "detección de fugas", "localización de fugas", "leak detection"),
        ("contexto", "redes de agua", "redes de distribución de agua", "water distribution networks"),
    )),
    ("ingenieria-vibracion", "Investigo el aislamiento de vibraciones en maquinaria industrial.", (
        ("objeto", "aislamiento de vibraciones", "aislamiento vibratorio", "vibration isolation"),
        ("contexto", "maquinaria industrial", "máquinas industriales", "industrial machinery"),
    )),
    ("ingenieria-ruido", "Busco reducción del ruido en sistemas de ventilación.", (
        ("objeto", "reducción del ruido", "atenuación del ruido", "noise reduction"),
        ("contexto", "sistemas de ventilación", "sistemas ventilatorios", "ventilation systems"),
    )),
    ("ingenieria-corrosion", "Busco artículos sobre corrosión por picaduras del acero inoxidable.", (
        ("objeto", "corrosión por picaduras", "corrosión por picado", "pitting corrosion"),
        ("contexto", "acero inoxidable", "aceros inoxidables", "stainless steel"),
    )),
    ("ingenieria-efluentes", "Quiero estudiar la recuperación de calor de efluentes industriales.", (
        ("objeto", "recuperación de calor", "recuperación térmica", "heat recovery"),
        ("contexto", "efluentes industriales", "efluentes de procesos industriales", "industrial effluents"),
    )),
    ("social-presupuestos", "Busco estudios de participación ciudadana en presupuestos municipales.", (
        ("objeto", "participación ciudadana", "participación cívica", "citizen participation"),
        ("contexto", "presupuestos municipales", "presupuesto municipal", "municipal budgets"),
    )),
    ("social-transporte", "Quiero investigar accesibilidad del transporte público en barrios periféricos.", (
        ("objeto", "accesibilidad del transporte público", "acceso al transporte público", "public transport accessibility"),
        ("contexto", "barrios periféricos", "barrios de la periferia", "peripheral neighborhoods"),
    )),
    ("social-cuidado", "Me interesa el trabajo de cuidados no remunerado en hogares rurales.", (
        ("objeto", "cuidados no remunerado", "trabajo de cuidados no remunerado", "unpaid care work"),
        ("contexto", "hogares rurales", "hogares del medio rural", "rural households"),
    )),
    ("social-arriendo", "Busco estudios de segregación residencial y alquiler de vivienda.", (
        ("objeto", "segregación residencial", "segregación espacial residencial", "residential segregation"),
        ("contexto", "alquiler de vivienda", "arrendamiento residencial", "housing rental"),
    )),
    ("social-desplazamiento", "Necesito estudios sobre redes de apoyo de personas desplazadas internamente.", (
        ("objeto", "redes de apoyo", "redes de apoyo social", "support networks"),
        ("poblacion", "personas desplazadas internamente", "población desplazada interna", "internally displaced persons"),
    )),
    ("humanidades-oralidad", "Quiero investigar narrativa oral en comunidades indígenas.", (
        ("objeto", "narrativa oral", "relatos orales", "oral narratives"),
        ("poblacion", "comunidades indígenas", "comunidades originarias", "Indigenous communities"),
    )),
    ("humanidades-prensa", "Busco prensa obrera en América Latina.", (
        ("objeto", "prensa obrera", "prensa de trabajadores", "labor press"),
        ("contexto", "América Latina", "Latinoamérica", "Latin America"),
    )),
    ("humanidades-memoria", "Busco archivos fotográficos para estudiar memoria urbana.", (
        ("metodo", "archivos fotográficos", "archivos de fotografía", "photographic archives"),
        ("objeto", "memoria urbana", "memoria de la ciudad", "urban memory"),
    )),
    ("humanidades-teatro", "Quiero literatura sobre teatro de títeres y memoria colectiva.", (
        ("objeto", "teatro de títeres", "teatro de marionetas", "puppet theatre"),
        ("objeto", "memoria colectiva", "memoria compartida", "collective memory"),
    )),
    ("humanidades-conservacion", "Busco conservación de manuscritos en bibliotecas patrimoniales.", (
        ("metodo", "conservación de manuscritos", "preservación de manuscritos", "manuscript preservation"),
        ("contexto", "bibliotecas patrimoniales", "bibliotecas de patrimonio", "heritage libraries"),
    )),
)


def map_seed(concepts):
    return {"mapa_conceptos": {"conceptos": [
        {"rol": role, "texto_usuario": anchor, "terminos": [
            {"texto": anchor, "idioma": "es", "tipo": "canonico"},
            {"texto": alternative, "idioma": "es", "tipo": "sinonimo"},
            {"texto": english, "idioma": "en", "tipo": "traduccion"},
        ]} for role, anchor, alternative, english in concepts
    ]}}


def create_seed(*, key, source, content, dependencies=(), using="default"):
    with transaction.atomic(using=using):
        return _create_seed(key=key, source=source, content=content, dependencies=dependencies, using=using)


def _create_seed(*, key, source, content, dependencies, using):
    example, created = RagExample.objects.using(using).get_or_create(key=key, defaults={"seed_source": source})
    if not created:
        return False
    revision = RagRevision.objects.using(using).create(example=example, number=1, **content)
    for dependency in capture_dependencies(dependencies, using=using):
        RagDependency.objects.using(using).create(revision=revision, **dependency)
    RagReviewEvent.objects.using(using).create(example=example, revision=revision, action="seeded",
                                              reason="Borrador inicial; requiere revisión y aprobación humana.")
    return True


def seed_examples(*, using="default"):
    created = skipped = 0
    for key, stage, prompt, response, guidance in GENERAL_SEEDS:
        added = create_seed(key=key, source="general-v1", using=using, content={
            "stage": stage, "scope": "general", "language": "es", "user_message": prompt,
            "expected_response": response, "guidance": guidance,
        })
        created += added
        skipped += not added

    for slug, prompt, concepts in MAP_SEEDS:
        added = create_seed(key=f"rag-map-{slug}-v1", source="concept-map-v1", using=using, content={
            "stage": "recommendation", "scope": "general", "language": "es", "user_message": prompt,
            "expected_response": map_seed(concepts),
            "guidance": "Usar anclas literales y separar ideas investigables. Revisar que cada alternativa conserve el alcance.",
        })
        created += added
        skipped += not added

    # Un borrador por programa con una ruta real programa -> revista -> plataforma.
    # No exigir publicación: la aprobación sí la exigirá. No fabricar temas a
    # partir de un nombre de programa ni traducir títulos sin revisión humana.
    links = SharedJournalAcademicProgram.objects.using(using).filter(
        academic_program__deleted_at__isnull=True, journal__deleted_at__isnull=True,
    ).select_related("academic_program").order_by("academic_program_id", "journal_id", "pk")
    platform_links = SharedJournalPlatform.objects.using(using).filter(
        journal__deleted_at__isnull=True, platform__deleted_at__isnull=True,
    ).order_by("journal_id", "platform_id", "pk")
    platform_for_journal = {}
    for link in platform_links:
        platform_for_journal.setdefault(link.journal_id, link.pk)
    existing_programs = set(RagDependency.objects.using(using).filter(
        kind="program", revision__example__seed_source=CATALOG_SOURCE,
    ).values_list("object_id", flat=True))
    areas_for_program = {}
    for area_link in SharedAcademicProgramKnowledgeArea.objects.using(using).filter(
        academic_program__deleted_at__isnull=True, knowledge_area__deleted_at__isnull=True,
    ):
        areas_for_program.setdefault(area_link.academic_program_id, []).append(
            {"kind": "program_area", "object_id": area_link.pk})
    processed = set()
    for link in links:
        program_id = link.academic_program_id
        if program_id in processed or link.journal_id not in platform_for_journal:
            continue
        processed.add(program_id)
        if program_id in existing_programs:
            skipped += 1
            continue
        snapshot = DependencySnapshot([("program", program_id)], using=using)
        program_key = snapshot.source_key("program", program_id)
        added = create_seed(key="rag-program-" + digest(program_key)[:40], source=CATALOG_SOURCE,
                            using=using, dependencies=[
                                {"kind": "journal_program", "object_id": link.pk},
                                {"kind": "journal_platform", "object_id": platform_for_journal[link.journal_id]},
                            ] + areas_for_program.get(program_id, []), content={
                                "stage": "clarification", "scope": "catalog", "language": "es",
                                "user_message": f"Busco literatura para {link.academic_program.name}.",
                                "context": {"destinatario": link.academic_program.name},
                                "expected_response": {"pregunta": "¿Qué tema o problema deseas investigar y con qué propósito?"},
                                "guidance": "Conservar el programa indicado y preguntar por el tema. La existencia de revistas relacionadas no permite inventar el objeto de investigación ni una cadena temática.",
                            })
        created += added
        skipped += not added
    return {"created": created, "skipped": skipped}
