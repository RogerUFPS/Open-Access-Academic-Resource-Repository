# Vocabulario de búsqueda

- `equivalents-v1.json`: familias revisadas del proyecto. Se aplican antes que
  el tesauro. Las propuestas del modelo sin respaldo no añaden términos.
- `unesco-thesaurus.json`: adaptación del [Tesauro UNESCO](https://vocabularies.unesco.org/browser/thesaurus/en/)
  publicado por UNESCO bajo [CC BY-SA 3.0 IGO](https://creativecommons.org/licenses/by-sa/3.0/igo/).
  El archivo derivado conserva la misma licencia. Se conservaron el ID de
  cada concepto, las etiquetas preferidas y alternativas en español e inglés,
  y las relaciones asociativas `skos:related`. Se omitió el resto del RDF.
  La huella del RDF original y la URL de descarga constan en el JSON.

El agente usa coincidencias exactas y no expande etiquetas ambiguas. Las
etiquetas de acceso del mismo concepto solo entran en un grupo `OR` si
conservan el núcleo de la denominación preferida y su polaridad. Por ejemplo,
una etiqueta para buscar un tema relacionado no se trata como sinónimo.
Las traducciones al inglés son alternativas para consultas en español si
el filtro de idioma no excluye inglés. Las relaciones con otro concepto
se sugieren por separado; nunca se convierten en sinónimos ni restricciones.
Los datos del tesauro se cargan localmente, sin enviar cada consulta a UNESCO.

Se eligió UNESCO como primera fuente por su cobertura transversal de
educación, ciencias, cultura, sociedad, información y economía, y por su
exportación SKOS con licencia explícita. [EuroVoc](https://op.europa.eu/en/web/eu-vocabularies/eurovoc)
cubre actividades y políticas de la Unión Europea; [AGROVOC](https://www.fao.org/agrovoc/about)
aporta más detalle en agricultura y alimentación. El tamaño de un tesauro no
basta para añadir sus etiquetas: cada fuente tiene un alcance editorial
propio, y una relación entre dos conceptos no acredita equivalencia.

`specialized-vocabulary.json` incorpora una selección pequeña, con identificador
de concepto y fecha. **Medical Subject Headings (MeSH), U.S. National Library of
Medicine**, edición 2026, aporta los descriptores ingleses de salud y tecnología.
Las correspondencias en español y portugués son mapeos del proyecto; no se
redistribuyen archivos de traducción de DeCS/MeSH. La NLM no avala el producto.
**AGROVOC**, Organización de las Naciones Unidas para la Alimentación y la
Agricultura, edición 2026-12-04, CC BY 4.0, aporta descriptores de agricultura y
ambiente con correspondencias revisadas. Los datos de **OpenAlex**, OurResearch,
CC0, se usan únicamente como temas de exploración: una categoría de OpenAlex
no constituye un equivalente. Estas selecciones no representan la totalidad
ni necesariamente la edición más reciente de las fuentes.

Para actualizarlo, descarga el [RDF/XML oficial](https://vocabularies.unesco.org/exports/thesaurus/latest/unesco-thesaurus.rdf)
y ejecuta `Agent/scripts/import_unesco_thesaurus.py <archivo.rdf>` dentro de
Docker. Revisa el cambio de huella y repite la evaluación antes de sustituir
el JSON versionado.
