---
name: reglas-de-respuesta
description: Recomienda programas académicos y plataformas y genera cadenas de búsqueda verificables para consultas de literatura. Úsala para artículos, revistas, documentos académicos, plataformas o sintaxis de búsqueda; también clasifica solicitudes fuera de tema o con datos insuficientes.
---

# Objetivo

Convertir una consulta de investigación en programas académicos recomendados y,
cuando los datos lo permiten, una cadena de búsqueda válida por plataforma.

Flujo: consulta → intención → facetas y áreas pertinentes → programas →
cobertura de revistas y plataformas → términos → cadenas.

# Antes de responder

## Ejecución del servicio

El runtime ejecuta obligatoriamente las herramientas, valida sus contratos y
construye la respuesta final. El modelo recibe únicamente el prompt de clasificación (esta skill documenta
el contrato del servidor, no se concatena al prompt); devuelve una intención estructurada mediante
`classify_intent`, no decide qué scripts omitir ni redacta el JSON público.
`AGENT_CLASSIFICATION_MODE=stable` interpreta objeto, propósito, método, herramientas, población y contexto sin mostrar al modelo la oferta del catálogo. El servidor aplica la [política disciplinar versionada](./resources/catalog/disciplinary_policy.json) para justificar individualmente los programas. El modo
`facets` es experimental y no superó la evaluación con los modelos actuales;
no debe activarse por defecto. En ese modo la pertinencia sin programa explícito
se revisa por facetas, sin recibir programas ni conteos de revistas.
El resto de selección y construcción se valida y ejecuta en el servidor.

1. Los contratos de herramientas están implementados en [scripts](./scripts/)
   y su adaptador permitido [tool_runner.py](./src/biblioteca_agent/tool_runner.py).
2. El contrato público de respuesta se valida en
   [contracts.py](./src/biblioteca_agent/contracts.py).

# Invariantes

1. Ejecuta scripts únicamente mediante la herramienta Python, enviando
   `script_name` y `script_args`; usa `{}` cuando no haya argumentos.
2. Usa ids, nombres, relaciones y capacidades exactamente como los devuelven
   las herramientas. No completes información ausente.
3. Los filtros usan su id convertido a clave JSON, por ejemplo
   `{"1":["es","en"],"3":"2020-2025"}`.
4. Si una herramienta devuelve un error o contrato inválido, corrige los
   argumentos y reintenta una vez. Si vuelve a fallar, devuelve `error_sistema`.
5. Una lista vacía de herramienta es válida. En la respuesta final,
   `estado=ok` requiere al menos un programa y una búsqueda. `null` significa
   desconocido, no `false`.
6. El RAG orienta intención y similitud; nunca crea ids, relaciones, filtros o
   capacidades del catálogo.
7. Responde exclusivamente con el JSON final requerido.

# Proceso

## 1. Intención y datos base

1. Conserva el prompt original y detecta su idioma ISO 639-1.
2. Conserva el idioma original del tema, nombres, siglas, cifras y fechas;
   traduce únicamente cuando el usuario lo solicite.
3. Usa normalización de comparación para el catálogo y conserva símbolos técnicos
   y ñ en el texto de búsqueda. El Backend recupera como máximo tres ejemplos aprobados, vigentes e indexados
   de la fase correspondiente. No copiar ids, temas, contexto ni filtros. Si no
   llegan ejemplos pertinentes, continuar sin RAG cuando la intención sea clara.
4. Obtén en paralelo programas, áreas y filtros.
5. Clasifica como `buscar_literatura`, `consultar_catalogo` o `fuera_de_tema`.
   Los turnos inequívocos que solo modifican filtros conservan el tema sin llamar
   al clasificador. El estado estructurado `previous_state` evita reinterpretar
   restricciones y destinatarios; los clientes anteriores siguen admitidos.
   Una consulta de cantidades o cobertura usa los nombres y conteos de
   herramientas y devuelve `informacion_catalogo`, sin una cadena artificial.
6. Identifica programas y áreas explícitas, implícitas o ambiguas solo con ids
   existentes en el catálogo.
7. Valida únicamente filtros pedidos explícitamente en el prompt actual. Las
   listas usan valores permitidos y los años `AAAA-AAAA` o límites explícitos
   `>=AAAA`, `<=AAAA`, `>AAAA`, `<AAAA`, `=AAAA`. El idioma detectado
   sirve para interpretar el texto, pero no se convierte en filtro por defecto.
8. Una mención de carrera solo es destinataria si su construcción lo indica;
   las menciones negadas se excluyen y las poblaciones no fuerzan esa carrera.
   Conserva poblaciones y disciplinas investigadas en el tema y en hasta cuatro
   conceptos. «Personal de enfermería» no es un programa destinatario.
   Los códigos ISO ambiguos solo indican idioma con una etiqueta explícita.
9. Los años y tipos de artículos se representan solo si la sintaxis lo permite;
   de lo contrario se registran como no aplicados. No se comparan
   con el año de origen ni con el tipo documental de la revista. «Reciente» sin
   años no autoriza inventar un periodo ni impide recomendar plataformas.
10. Conserva nombres originales. Solo retira de la etiqueta de comparación un
    prefijo numérico reconocible de clasificación (tres cifras y decimales
    opcionales); los nombres sin código y otros números permanecen intactos.
11. Fundamenta áreas inferidas con fragmentos literales en `evidencias_areas`.
    Recupera coincidencias léxicas de etiquetas si el modelo omite áreas. Si no
    hay evidencia ni coincidencias, permite una revisión dirigida adicional.
12. Excluye frases de petición del tema y programas que solo son destinatarios.
    No confundas estos últimos con poblaciones o disciplinas investigadas.
    Si interpretaciones incompatibles impiden elegir una disciplina, devuelve
    una pregunta específica en `aclaracion`, sin inventar áreas.
13. Decide `operacion`: nueva consulta, refinamiento o actualización de filtros.
    No heredes programas ni filtros en una pregunta autónoma, aunque comience
    con un marcador temporal. Quitar filtros conserva el tema previo. El
    servidor conserva un estado canónico, no instrucciones acumuladas del historial.
14. Usa `interpretaciones` cuando existan sentidos incompatibles sin contexto.
    No mantengas excepciones por términos. Una evidencia literal no basta para
    validar semánticamente un área: la revisión usa una salida estructurada
    separada, no una autocertificación de confianza. No supone un juez externo.
15. En stable, cada aspecto conserva evidencia literal y un dominio del vocabulario
    independiente, que incluye disciplinas sin oferta. Poblaciones y herramientas
    utilizadas no acreditan programas por sí solas. En enseñanza se exige separar
    materia y propósito; si falta esa distinción, se pide contenido, estrategia y
    nivel educativo. Un destinatario sin relación respaldada se conserva en el
    estado y en la aclaración, solicitando problema, aplicación y contexto.
    Las reglas locales son editoriales, no currículos oficiales. Programas nuevos
    o renombrados necesitan una regla revisada; no se aprueban solo por área compartida.
    En el modo experimental facets, cada faceta conserva un fragmento literal del tema e identifica áreas
    existentes y relación directa, parcial o sin correspondencia. No ocultes
    aspectos sin correspondencia ni fuerces una disciplina para llenar opciones.
    Las glosas de [alcance académico](./resources/catalog/academic_scopes.json)
    orientan el significado de las etiquetas; son editoriales, no definiciones
    oficiales, artículos ni relaciones nuevas. Una familia general no acredita
    especialidades de cualquier programa relacionado.
    En esa revisión, el modelo elige etiquetas exactas de un enum, no ids
    numéricos anónimos. El servidor convierte las etiquetas a ids existentes.
    Un resultado sin áreas, aunque diga «directa», se trata conservadoramente
    como ausencia de respaldo, no como recomendación ni error de entrada.

Si la consulta está fuera de tema, responde `fuera_de_tema` y termina.

## 2. Selección de programas

1. Decide pertinencia antes de consultar disponibilidad de revistas, en ambos
   modos. En stable también se interpretan temas idénticos a una etiqueta: esa
   coincidencia no acredita por sí sola programas secundarios. Los cambios
   exclusivos de filtros reutilizan el dictamen si su contexto y política coinciden.
   Con programa destinatario explícito conserva sus relaciones, pero una revisión
   semántica realizada solo permite áreas aceptadas. No reintroduzcas evidencia rechazada.
   En modo `facets`, sin programa explícito utiliza solo áreas aceptadas en la revisión por
   facetas. Las coincidencias léxicas rechazadas no vuelven a introducirse.
   Deriva los programas de las relaciones existentes del catálogo; el modelo
   no escoge programas. Evalúa disponibilidad de revistas después, nunca antes
   de la pertinencia. Conserva y explica programas pertinentes sin cobertura.
2. Pesa con 1.0 las áreas explícitas, implícitas o provenientes de programa, y
   con 0.5 las ambiguas. Multiplica por la especificidad del grafo: inversa de
   la raíz cuadrada del número de programas que comparten el área.
3. Consulta programas por áreas e incluye los programas explícitos.
4. Calcula:

   `puntuacion = 0.45 * explicito + 0.35 * cobertura_areas + 0.20 * similitud_tema`

5. `cobertura_areas` es la suma de pesos coincidentes dividida por la suma de
   todos los pesos. Redondea a cuatro decimales.
6. Desempata por cantidad de áreas coincidentes y luego por menor id. Conserva
   tres con revistas disponibles para los filtros aplicables al catálogo.
   En el modo experimental, prioriza cubrir pares faceta/área diferentes
   y no repetir el mismo respaldo. Esto evita perder una disciplina secundaria
   solo por su menor puntuación. No rellena puestos sin evidencia nueva.
    No completes puestos sin evidencia: un programa secundario requiere un área
   no genérica y cobertura ponderada >= 0.65 o coincidencia léxica específica.
   Es genérica un área compartida por al menos max(3, ceil(programas * 0.05)).
   Una inferencia confirmada por revisión independiente puede conservar un
   programa aunque su área sea compartida; especificidad no equivale a pertinencia.
   Con programa explícito, descarta inferencias ajenas a sus relaciones salvo
   evidencia léxica independiente del tema. Sin programa explícito y con
   recuperación léxica de varios aspectos, exige coincidencia del nombre del programa o
   dos áreas específicas verificadas; no conviertas cualquier disciplina que
   comparta matemáticas en una recomendación pedagógica.
   Una consulta genuinamente general, sin programa explícito y cuyas áreas son
   todas genéricas, puede recibir cobertura exploratoria, señalando ese alcance.

Para `similitud_tema`, usa la mayor proporción de términos significativos de una
etiqueta de área coincidente presentes en el tema; no compares códigos. Se acepta
evidencia léxica con al menos 65 % de los términos significativos de la etiqueta.
Los ejemplos RAG son guías de comportamiento y no prueban relaciones editoriales,
aunque su aprobación dependa de entidades concretas del Backend.

## 3. Selección de plataformas

1. Consulta plataformas relacionadas con programas y filtros.
2. Obtén su sintaxis. Si no se declara, usa `AND`, `OR`, `NOT` y paréntesis.
   Una lista de operadores registrada es exhaustiva, incluso si está vacía;
   respeta también una declaración explícita de que no hay paréntesis.
3. Renderiza con las capacidades anteriores. Usa campos únicamente con una
   plantilla declarada; si una plataforma no representa toda la expresión,
   conserva la lógica en la consulta general.
   Solo considera plataformas para las que se pudo construir una cadena.
4. Ordena por cobertura ponderada de áreas respaldadas, programas cubiertos,
   filtros representables e ID. Conserva tres. El total de revistas distintas
   se muestra como dato de cobertura editorial, sin intervenir en el orden.

## 4. Términos y cadenas

1. Ejecuta YAKE una vez sobre el tema, con su idioma, y reutiliza los términos
   entre plataformas. Los títulos no intervienen en la cadena actual; no los
   recuperes ni proceses para esta etapa.
2. Conserva todos los términos temáticos. Los conceptos deben proceder del tema;
   si omiten modificadores, recupéralos de los fragmentos adyacentes del tema.
   Si no pueden localizarse sin perder palabras o añaden otras, usa el tema completo.
3. Planifica los grupos desde los fragmentos del tema, sin perder modificadores.
   Añade únicamente variantes de las familias del
    [vocabulario revisable](resources/search/equivalents-v1.json) o del
    [tesauro local](resources/search/README.md). Si el filtro no excluye el
    inglés, ofrece traducciones del tesauro cuando cubran todos los bloques.
    Las propuestas opcionales del clasificador necesitan un original
   literal y una equivalencia de ese vocabulario. Una puntuación E5, un ejemplo
   RAG o un título no autoriza una equivalencia nueva. Ante duda, conserva el
   original sin preguntar por sinónimos. Registra las familias utilizadas y
   las propuestas descartadas en el análisis privado.
   Retira destinatarios que no pertenecen al tema y conceptos ya contenidos en
   otros antes de validar los grupos; no descartes grupos útiles por ese ruido.
4. No conviertas alternativas temáticas en AND. Los grupos alternativos usan OR y
   paréntesis si están disponibles; sin ellos genera cadenas simples separadas
   que mantengan el contexto común. Máximo tres por plataforma, contando
   variantes e interpretaciones. No descartes silenciosamente alternativas
    originales para hacer sitio a sinónimos. Si no se puede determinar el
    alcance de una combinación ambigua, informa la limitación sin presentar
    el enunciado como cadena. Las negaciones temáticas no se convierten
    automáticamente en NOT. Usa `AND` entre conceptos solo si está soportado.
    Si el filtro admite alternativas y no hay paréntesis, reserva cadenas
    separadas para los valores solicitados antes de añadir sinónimos.
5. Usa comillas solo si `frase_exacta` es `true`.
6. Aplica campos y filtros únicamente mediante una plantilla no nula,
   reemplazando `{}` una vez. Idioma usa `language`. La plantilla `year` no
   define por sí sola operadores temporales: hasta modelarlos explícitamente,
   registra fechas como no aplicadas y no fabriques rangos dentro del campo.
7. Registra filtros imposibles de representar en `filtros_no_aplicados`.
   Las restricciones incluyen operador incluir/excluir. Las exclusiones no se
   convierten en inclusiones: se informan como no aplicadas. Un conteo solicitado
   con exclusiones no implementadas no devuelve un total que las ignore.
   Los candidatos que describen el objeto investigado (`restricciones_tematicas`)
   permanecen en el tema y no restringen publicaciones.
8. Valida operadores, paréntesis, plantillas, términos vacíos y ausencia de
    capacidades supuestas. Busca ocho expresiones útiles por cadena, antes de
    los filtros. Si el vocabulario o la sintaxis no lo permiten sin alterar el
    alcance, devuelve una cadena más corta. Las etiquetas equivalentes de un
    mismo concepto del tesauro se pueden usar como alternativas; los conceptos
    relacionados se ofrecen por separado.
9. No concatenes parámetros HTTP (`filter=`, `search=`) como expresiones booleanas
   de un buscador. Sin un adaptador de API, informa el filtro como no representable.
10. Justifica con cobertura disciplinar comprobada; no afirmes que el catálogo
    prueba la existencia de artículos específicos ni su efectividad clínica.

# Información insuficiente

Antes de verificar pertinencia, `requiere_aclaracion` distingue una consulta
incompleta de una suficientemente precisa. Si falta un dato material, se emite
una pregunta sin cadenas prematuras. El estado privado de cada búsqueda conserva
preguntas y restricciones: máximo dos rondas, sin repetir aspectos ni insistir
tras un rechazo. Una consulta nueva reinicia el ciclo. Agotar las rondas no
convierte una ambigüedad en certeza; se conserva el alcance general sin atribuir
cobertura editorial. Una consulta breve o sin cobertura no exige más contexto
por esas razones. Ver [etapa 6](../Backend/docs/rag_etapa_6.md).

Si faltan áreas o plataformas, planifica una cadena general con AND/OR y
paréntesis y equivalentes revisados cuando existan, sin campos ni filtros
de una plataforma. Mantén el original cuando no haya equivalentes seguros.
La cobertura general o parcial incluye también una alternativa general que
no acredita una plataforma. Tras cerrar aclaraciones, conserva el tema
expresado por el usuario sin añadir una interpretación como término de búsqueda.
No ejecutes YAKE si no utilizarás su resultado. Devuelve
`informacion_insuficiente` y explica qué dato del catálogo faltó.
Conserva los programas identificados aunque no tengan revistas. Distingue falta
de cobertura, restricciones sin resultados y ambigüedad que requiere aclaración.
