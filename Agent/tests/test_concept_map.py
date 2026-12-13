import unittest
import re
from unittest.mock import AsyncMock, patch

from biblioteca_agent.concept_map import (
    Concept, ConceptDraft, ConceptReview, GENERAL_CAPABILITIES, SearchMap, Term, build_map, render_variants, valid_chain,
)
from biblioteca_agent.contracts import QueryRequest, QueryState, RecommendationResponse
from biblioteca_agent.runtime import AgentRuntime, Intent


def draft(*groups):
    return ConceptDraft.model_validate({"conceptos": [
        {"rol": role, "texto_usuario": anchor, "terminos": [
            {"texto": text, "idioma": language, "tipo": kind} for text, language, kind in terms
        ]} for role, anchor, terms in groups
    ]})


class MapTests(unittest.TestCase):
    def test_bilingual_requires_translations_and_preserves_core_concepts(self):
        topic = "diagnóstico por imagen de cáncer de mama"
        proposal = draft(
            ("metodo", "diagnóstico por imagen", [("diagnostic imaging", "en", "traduccion")]),
            ("objeto", "cáncer de mama", [("oncología", "es", "sinonimo")]),
        )
        plan, _ = build_map(topic, "es", draft=proposal, accepted=[0])
        variants, _ = render_variants(plan, GENERAL_CAPABILITIES)
        rendered = dict(variants)
        self.assertEqual(rendered["precisa"], '"diagnóstico por imagen" AND "cáncer de mama"')
        self.assertIn('"diagnostic imaging"', rendered["bilingue"])
        self.assertIn('"cáncer de mama"', rendered["bilingue"])
        self.assertNotIn("oncología", str(variants))
        plan, _ = build_map("gentrificación en polifonías cerámicas", "es")
        self.assertNotIn("bilingue", dict(render_variants(plan, GENERAL_CAPABILITIES)[0]))

    def test_unanchored_map_cannot_drop_population_or_import_new_topic(self):
        proposal = draft(
            ("objeto", "ansiedad", [("ansiedad", "es", "canonico")]),
            ("contexto", "migración", [("migration", "en", "traduccion")]),
        )
        plan, trace = build_map("ansiedad en estudiantes universitarios", "es", draft=proposal, accepted=[0])
        self.assertIn("estudiantes", trace["cobertura_faltante_en_mapa"])
        self.assertIn("estudiantes universitarios", str(render_variants(plan, GENERAL_CAPABILITIES)))
        self.assertNotIn("migration", str(plan))

    def test_age_and_exclusion_are_separate_from_operands(self):
        topic = "salud mental en adolescentes entre 13 y 18 años excluyendo depresión"
        plan, _ = build_map(topic, "es")
        strategies, _ = render_variants(plan, GENERAL_CAPABILITIES)
        self.assertIn("13 a 18 años", plan.notes[0])
        self.assertTrue(all("AND NOT depresión" in chain and "13" not in chain for _, chain in strategies))
        syntax = {**GENERAL_CAPABILITIES, "operadores": {"AND": True, "OR": True, "NOT": False}}
        strategies, omitted = render_variants(plan, syntax)
        self.assertTrue(omitted)
        self.assertTrue(all("depresión" not in chain for _, chain in strategies))

    def test_explicit_boolean_preserves_quotes_and_precedence(self):
        chain = '("energía solar" OR "energía eólica") AND NOT baterías'
        plan, _ = build_map(chain, "es")
        self.assertEqual(render_variants(plan, GENERAL_CAPABILITIES)[0], [("original", chain)])
        self.assertFalse(valid_chain('energía AND OR "almacenamiento"'))
        self.assertFalse(valid_chain('("energía solar" OR solar'))
        self.assertFalse(valid_chain('energía AND ""'))

    def test_coloquialism_is_corrected_with_source_trace(self):
        plan, trace = build_map("uso del celu en estudiantes", "es", draft=draft(
            ("objeto", "celu", [("celu", "es", "canonico")]),
            ("poblacion", "estudiantes", [("estudiantes", "es", "canonico")]),
        ))
        self.assertIn(("celu", "teléfono móvil"), trace["correcciones"])
        self.assertIn(("precisa", '"teléfono móvil" AND estudiantes'), render_variants(plan, GENERAL_CAPABILITIES)[0])

    def test_reviewer_cannot_broaden_regional_population(self):
        from biblioteca_agent.concept_map import review_candidates
        proposal = draft(("poblacion", "adolescentes latinoamericanos", [
            ("adolescents", "en", "traduccion"),
            ("población latinoamericana", "es", "sinonimo"),
            ("Latin American adolescents", "en", "traduccion"),
        ]))
        rows = review_candidates("salud mental en adolescentes latinoamericanos", proposal)
        self.assertEqual([term.texto for _, term in rows], ["Latin American adolescents"])

    def test_combined_anchor_never_makes_population_and_method_optional(self):
        topic = "redes sociales en la salud mental de adolescentes entre 13 y 18 años"
        proposal = draft(("objeto", "redes sociales en la salud mental de adolescentes", [
            ("mental health", "en", "traduccion"),
        ]))
        plan, _ = build_map(topic, "es", draft=proposal, accepted=[0])
        variants = render_variants(plan, GENERAL_CAPABILITIES)[0]
        self.assertTrue(variants)
        self.assertTrue(all({"redes sociales", "adolescentes"} <= set(chain.replace('"', '').split(" AND "))
                            for _, chain in variants))
        self.assertTrue(all(chain.count("13") == 0 for _, chain in variants))

    def test_negated_perspective_and_coordinated_facets_keep_their_scope(self):
        plan, _ = build_map("energías renovables desde una perspectiva económica y no ambiental", "es")
        precise = dict(render_variants(plan, GENERAL_CAPABILITIES)[0])["precisa"]
        self.assertEqual(precise, '"energías renovables" AND economía')
        self.assertIn("enfoque", plan.notes[0])
        plan, _ = build_map("efectos negativos y positivos de la energía nuclear", "es")
        precise = dict(render_variants(plan, GENERAL_CAPABILITIES)[0])["precisa"]
        self.assertIn('"energía nuclear"', precise)
        self.assertEqual(precise, '"energía nuclear"')
        self.assertIn("efectos negativos; efectos positivos", plan.notes[0])

    def test_budget_keeps_every_concept_and_truncation_is_platform_specific(self):
        groups = tuple(Concept(f"concepto{index}", "objeto", (
            Term(f"concepto{index}", "es", "canonico", "usuario"),
            *(Term(f"alternativa{index}{term}", "es", "sinonimo", "modelo") for term in range(6)),
            Term("investig" + chr(97 + index), "es", "truncamiento", "modelo"),
        )) for index in range(6))
        plan = SearchMap("es", groups)
        broad = dict(render_variants(plan, GENERAL_CAPABILITIES)[0])["amplia"]
        self.assertTrue(all(group.anchor in broad for group in groups))
        self.assertLessEqual(broad.count(" OR ") + broad.count(" AND ") + 1, 25)
        self.assertNotIn("*", broad)
        syntax = {**GENERAL_CAPABILITIES, "truncamiento": "{}*"}
        precise_and_broad = dict(render_variants(SearchMap("es", groups[:1]), syntax)[0])
        self.assertNotIn("*", precise_and_broad["precisa"])
        self.assertIn("investiga*", precise_and_broad["amplia"])

    def test_generic_success_without_catalog_is_a_valid_response(self):
        response = RecommendationResponse.model_validate({
            "estado": "ok", "mensaje": "Aquí tienes la cadena.", "programas_seleccionados": [],
            "busquedas": [{"plataforma_id": None, "plataforma": "generica", "cadena": '"salud mental"',
                           "justificacion": "Denominación principal.", "variante": "precisa"}],
            "filtros_no_aplicados": [],
        })
        self.assertIsNone(response.busquedas[0].plataforma_id)

    def test_rejected_sentence_is_decomposed_without_dropping_required_concepts(self):
        regressions = {
            "cáncer de mama en mujeres jóvenes especialmente en América Latina":
                ('"cáncer de mama"', '"mujeres jóvenes"', '"América Latina"'),
            "aprendizaje automático aplicado al diagnóstico médico especialmente en radiología":
                ('"aprendizaje automático"', '"diagnóstico médico"', "radiología"),
            "Machine learning aplicado a la detección de fraudes financieros":
                ('"machine learning"', "detección", '"fraudes financieros"'),
            "sueño y la memoria especialmente en estudiantes universitarios":
                ("sueño", "memoria", '"estudiantes universitarios"'),
            "determinantes sociales de la salud mental en adolescentes latinoamericanos":
                ('"determinantes sociales"', '"salud mental"', "adolescentes", '"América Latina"'),
        }
        for topic, operands in regressions.items():
            with self.subTest(topic=topic):
                plan, trace = build_map(topic, "es", draft=draft(("objeto", topic, [(topic, "es", "canonico")])))
                self.assertTrue(trace["fallback"])
                self.assertTrue(trace["grupos_descartados"])
                variants = dict(render_variants(plan, GENERAL_CAPABILITIES)[0])
                self.assertEqual(set(variants["precisa"].split(" AND ")), set(operands))
                self.assertTrue(all(len(phrase.split()) <= 4 for chain in variants.values()
                                    for phrase in re.findall(r'"([^"]+)"', chain)))

    def test_platform_variants_preserve_phrases_and_do_not_mix_translations(self):
        plan, _ = build_map("adolescentes en América Latina", "es")
        chains = dict(render_variants(plan, GENERAL_CAPABILITIES, platform=True)[0])
        self.assertIn('"América Latina"', chains["precisa"])
        self.assertIn('"Latin America"', chains["ingles"])
        self.assertNotIn("bilingue", chains)
        syntax = {**GENERAL_CAPABILITIES, "parentesis": False}
        chains = render_variants(plan, syntax, platform=True)[0]
        self.assertTrue(all(any(word in chain for word in ("adolescentes", '"Latin America"')) for _, chain in chains))
        self.assertFalse(any("adolescentes" in chain and '"Latin America"' in chain for _, chain in chains))

    def test_multiterm_exclusion_is_guidance_and_single_exclusion_can_be_scoped(self):
        topic = "contaminación del aire en niños excluyendo los efectos en adultos"
        plan, _ = build_map(topic, "es")
        self.assertFalse(plan.exclusions)
        self.assertIn("adultos", plan.notes[0])
        plan, _ = build_map("educación excluyendo programación", "es")
        syntax = {**GENERAL_CAPABILITIES, "exclusion_tematica": "(bibjson.title:{} OR abstract:{})"}
        self.assertIn("AND NOT (bibjson.title:programación OR abstract:programación)",
                      dict(render_variants(plan, syntax, platform=True)[0])["precisa"])

    def test_reviewer_cannot_accept_distinct_vocabulary_concept_or_short_acronym(self):
        from biblioteca_agent.concept_map import review_candidates
        proposal = draft(("objeto", "agua dulce", [
            ("agua potable", "es", "sinonimo"), ("AD", "es", "sigla"), ("Freshwater", "en", "traduccion"),
        ]))
        self.assertEqual([term.texto for _, term in review_candidates("agua dulce", proposal, "es", {"es", "en"})],
                         ["Freshwater"])


class DesignTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_requires_matching_taxonomy_and_contextual_substitution(self):
        from biblioteca_agent.request_context import analysis
        runtime = AgentRuntime()
        proposal = draft(("objeto", "gentrificación", [
            ("gentrification", "en", "traduccion"), ("reformas urbanas", "es", "sinonimo"),
        ]))
        runtime.search_tool = AsyncMock(return_value=ConceptReview.model_validate({"terminos": [
            {"id": 0, "relacion": "traduccion", "conserva_sentido": True},
            {"id": 1, "relacion": "equivalente", "conserva_sentido": False},
        ]}))
        details = {}
        token = analysis.set(details)
        try:
            with patch("biblioteca_agent.runtime.similarities", AsyncMock(return_value=[.92, .95])):
                accepted, _ = await runtime.review_map("gentrificación", proposal, "es", {"es", "en"})
        finally:
            analysis.reset(token)
        self.assertEqual(accepted, [0])
        self.assertEqual(details["revision_mapa"]["terminos"][1]["motivo"], "no_sustituible")

    async def test_explicit_expression_skips_map_model(self):
        runtime = AgentRuntime()
        runtime.search_tool = AsyncMock()
        prompt = 'Busca ("energía solar" OR "energía eólica") AND NOT baterías'
        topic = "(energia solar OR energia eolica) AND NOT baterias"
        plan, meanings = await runtime.design_search(QueryRequest(prompt=prompt), QueryState(tema=topic),
            Intent(tipo="buscar_literatura", tema=topic, idioma="es"), [], source=prompt)
        self.assertFalse(meanings)
        self.assertEqual(render_variants(plan, GENERAL_CAPABILITIES)[0][0][1], prompt.removeprefix("Busca "))
        runtime.search_tool.assert_not_awaited()
