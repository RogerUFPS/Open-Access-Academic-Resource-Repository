"""Casos nuevos agrupados por tema para separar desarrollo y reserva."""
import json


# Las tres traducciones de un tema permanecen en el mismo grupo. Estos
# casos paralelos miden robustez de idioma, no 129 temas independientes.
TOPICS = (
    ("el aislamiento social de cuidadores familiares", "social isolation among family caregivers", "isolamento social de cuidadores familiares"),
    ("la adaptación al calor en escuelas rurales", "heat adaptation in rural schools", "adaptação ao calor em escolas rurais"),
    ("el mantenimiento de puentes históricos", "maintenance of historic bridges", "manutenção de pontes históricas"),
    ("el acceso a bibliotecas en comunidades insulares", "access to libraries in island communities", "acesso a bibliotecas em comunidades insulares"),
    ("los pagos móviles en mercados informales", "mobile payments in informal markets", "pagamentos móveis em mercados informais"),
    ("el reciclaje de paneles fotovoltaicos", "recycling photovoltaic panels", "reciclagem de painéis fotovoltaicos"),
    ("la accesibilidad web de museos", "web accessibility in museums", "acessibilidade web em museus"),
    ("la participación vecinal en el presupuesto municipal", "resident participation in municipal budgeting", "participação comunitária no orçamento municipal"),
    ("los huertos escolares y la educación ambiental", "school gardens and environmental education", "hortas escolares e educação ambiental"),
    ("la restauración de manglares tras tormentas", "mangrove restoration after storms", "restauração de manguezais após tempestades"),
    ("la ansiedad matemática en docentes", "mathematics anxiety among teachers", "ansiedade matemática entre professores"),
    ("el control del ruido en bibliotecas universitarias", "noise control in university libraries", "controle de ruído em bibliotecas universitárias"),
    ("la interpretación simultánea en procesos judiciales", "simultaneous interpreting in court proceedings", "interpretação simultânea em processos judiciais"),
    ("la transparencia en cooperativas agrícolas", "transparency in agricultural cooperatives", "transparência em cooperativas agrícolas"),
    ("la financiación de vivienda social", "financing social housing", "financiamento de habitação social"),
    ("los circuitos flexibles para dispositivos portátiles", "flexible circuits for wearable devices", "circuitos flexíveis para dispositivos vestíveis"),
    ("la evaluación del pensamiento crítico en secundaria", "critical thinking assessment in secondary schools", "avaliação do pensamento crítico no ensino médio"),
    ("la prevención de caídas en adultos mayores", "fall prevention in older adults", "prevenção de quedas em idosos"),
    ("la preservación digital de archivos fotográficos", "digital preservation of photographic archives", "preservação digital de arquivos fotográficos"),
    ("la segregación residencial en ciudades intermedias", "residential segregation in midsized cities", "segregação residencial em cidades médias"),
    ("la recuperación de fósforo en aguas residuales", "phosphorus recovery from wastewater", "recuperação de fósforo de águas residuais"),
    ("la reducción del desperdicio en comedores escolares", "food waste reduction in school cafeterias", "redução do desperdício em refeitórios escolares"),
    ("el subtitulado accesible en documentales", "accessible captioning in documentaries", "legendagem acessível em documentários"),
    ("la alfabetización mediática de personas mayores", "media literacy among older adults", "alfabetização midiática de pessoas idosas"),
    ("las tarifas de transporte para estudiantes", "public transport fares for students", "tarifas de transporte coletivo para estudantes"),
    ("la evaluación de suelos con imágenes satelitales", "soil assessment using satellite imagery", "avaliação do solo com imagens de satélite"),
    ("la informalidad laboral en la construcción", "informal employment in construction", "informalidade no trabalho na construção civil"),
    ("los contratos públicos y las pequeñas empresas", "public procurement and small businesses", "compras públicas e pequenas empresas"),
    ("las cubiertas verdes y el confort térmico", "green roofs and thermal comfort", "telhados verdes e conforto térmico"),
    ("la impresión 3D de materiales cerámicos", "3D printing of ceramic materials", "impressão 3D de materiais cerâmicos"),
    ("los archivos sonoros en lenguas indígenas", "sound archives in Indigenous languages", "arquivos sonoros em línguas indígenas"),
    ("la adopción de software libre en municipios", "open-source software adoption in municipalities", "adoção de software livre em municípios"),
    ("la comunicación científica durante inundaciones", "science communication during floods", "comunicação científica durante inundações"),
    ("la formación docente en educación inclusiva", "teacher training in inclusive education", "formação docente em educação inclusiva"),
    ("la planificación del transporte nocturno", "night transit planning", "planejamento do transporte noturno"),
    ("las cadenas de frío en mercados pesqueros", "cold chains in fish markets", "cadeias do frio em mercados pesqueiros"),
    ("el impacto de la luz nocturna en aves urbanas", "effects of nighttime lighting on urban birds", "efeitos da luz noturna sobre aves urbanas"),
    ("la brecha salarial en empresas familiares", "wage gaps in family businesses", "diferenças salariais em empresas familiares"),
    ("la evaluación de daños por granizo en cultivos", "hail damage assessment in crops", "avaliação de danos por granizo em lavouras"),
    ("el periodismo de datos en medios locales", "data journalism in local media", "jornalismo de dados em meios locais"),
    ("la calidad del aire interior en guarderías", "indoor air quality in daycare centers", "qualidade do ar interior em creches"),
    ("la percepción de seguridad en ciclovías", "perceived safety on bicycle lanes", "percepção de segurança em ciclovias"),
    ("la memoria oral en barrios portuarios", "oral memory in port neighborhoods", "memória oral em bairros portuários"),
)

EDGE_CASES = (
    ("desarrollo", ("Find recent studies of educatinal robotics in rural schools",)),
    ("desarrollo", ("Quero artigos sobre acessiblidade digital para idosos em português",)),
    ("desarrollo", ('Busca ("energía solar" OR "energía eólica") AND almacenamiento',)),
    ("desarrollo", ("Busca trabajos sobre sueño y memoria en estudiantes universitarios",
                    "Solo publicados en inglés", "Ahora sobre biodiversidad marina")),
    ("desarrollo", ("Busca sobre bancos", "Me refiero a bancos de sangre")),
    ("reserva", ("Quero estudos sobre TiO2 em revestimentos de vidro, publicados em português",)),
    ("reserva", ("What evidence is available on moisture damage in wooden footbridges, especially in coastal parks, "
                 "using repeated field inspections across seasons and focusing on connections rather than deck coatings?",)),
    ("reserva", ("Search for MRI in sports medicine", "Only review articles since 2021")),
    ("reserva", ("Onde encontrar pesquisas sobre José Saramago em Portugal?",)),
)


def cases():
    templates = ("Busco investigaciones sobre {}.", "Find studies on {}.", "Quero pesquisas sobre {}.")
    for index, topics in enumerate(TOPICS, 1):
        group = "reserva" if index % 4 == 0 else "desarrollo"
        for language, template, topic in zip(("es", "en", "pt"), templates, topics):
            yield {"id": f"NEW-{index:03}-{language}", "grupo": group, "prompt": template.format(topic)}
    for index, (group, turns) in enumerate(EDGE_CASES, 1):
        yield {"id": f"TURN-{index:02}", "grupo": group, "turnos": turns}


if __name__ == "__main__":
    for case in cases():
        print(json.dumps(case, ensure_ascii=False))
