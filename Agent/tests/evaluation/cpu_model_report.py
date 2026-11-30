"""Compara un ensayo CPU con las respuestas guardadas de otros modelos."""
import argparse
import html
import json
from pathlib import Path

from cpu_report import rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--variant', default='qwen3b')
    parser.add_argument('--label', default='3b-q4')
    parser.add_argument('--model-name', default='Qwen2.5-3B-Instruct Q4_K_M')
    parser.add_argument('--previous-3b', type=Path)
    parser.add_argument('--report-name', default='comparacion-3b')
    args = parser.parse_args()
    variants = [('8b-q4', args.baseline, 'q4'), ('8b-q8', args.baseline, 'q8')]
    if args.previous_3b:
        variants.append(('3b-q4', args.previous_3b, 'qwen3b'))
    if args.label in {label for label, _, _ in variants}:
        parser.error('--label debe diferenciar al candidato de las referencias')
    references = [label for label, _, _ in variants]
    variants.append((args.label, args.candidate, args.variant))
    comparison_key = 'comparacion_3b' if args.variant == 'qwen3b' else 'comparacion_candidato'
    results, metrics, digests = {}, {}, {}
    for label, folder, key in variants:
        state = json.loads((folder / 'estado.json').read_text())
        recorded = rows(folder / f'{key}-respuestas.jsonl')
        cases = {r['caso']: r for r in recorded if 'caso' in r}
        results[label] = cases
        digests[label] = next((r['catalog_digest'] for r in recorded if r.get('evento') == 'inicio'), None)
        readings = [r for r in rows(folder / 'recursos.jsonl')
                    if r['variante'] == key and r['fase'] in ('arranque', 'consultas')]
        metrics[label] = {**state['resultados'].get(key, {}),
                         'fase': state['fase'], 'casos': len(cases),
                         'contratos_validos': sum(r.get('contrato_valido', False) for r in cases.values()),
                         'estados_esperados': sum(r.get('cumple_estado', False) for r in cases.values()),
                         'cumplen_expectativas': sum(r.get('correcto', False) for r in cases.values()),
                         'inferencias': sum(len(r.get('analisis', {}).get('inferencias', [])) for r in cases.values()),
                         'rss_modelo_max_mib': max((r.get('modelo_rss_mb', 0) for r in readings), default=0),
                         'swap_host_max_mib': max((r['swap_usada_mb'] for r in readings), default=0)}
    comparisons = []
    for key in dict.fromkeys(k for cases in results.values() for k in cases):
        records = {label: cases.get(key, {}) for label, cases in results.items()}
        candidate = records[args.label].get('respuesta')
        equality = {}
        for label in references:
            baseline = records[label].get('respuesta')
            equality[label] = None if candidate is None or baseline is None else {
                'respuesta_identica': candidate == baseline,
                'mismo_estado': candidate['estado'] == baseline['estado'],
                'mismos_programas': [p['id'] for p in candidate['programas_seleccionados']] ==
                                   [p['id'] for p in baseline['programas_seleccionados']],
                'mismas_cadenas': [(s['plataforma_id'], s['cadena']) for s in candidate['busquedas']] ==
                                 [(s['plataforma_id'], s['cadena']) for s in baseline['busquedas']]}
        comparisons.append({'caso': key, 'prompt': next(r['prompt'] for r in records.values() if r),
                            comparison_key: equality, 'resultados': records})
    notes_path = args.candidate / 'observaciones.json'
    notes = json.loads(notes_path.read_text()) if notes_path.exists() else []
    limits = ['Qwen3-4B y Qwen3-8B pertenecen a la misma generación; Qwen2.5-3B cambia también de generación. Comparar con 3B no aísla el efecto del número de parámetros.',
              'Se reutilizan los resultados de referencia anteriores; no se vuelven a ejecutar esos modelos.',
              'Seis casos, una ejecución por modelo: no demuestran equivalencia general ni exactitud académica.',
              'La coincidencia de estados o listas vacías no implica que una respuesta sea correcta o útil; revisar el contenido completo.',
              'El seguimiento depende del estado producido en la primera consulta; se comprueba si logra resolverlo sin nuevas inferencias.',
              'Las decisiones del modelo pueden cambiar el número de inferencias y la reutilización del estado; las latencias no miden únicamente la velocidad de los pesos.',
              'La swap corresponde al host completo y ya estaba en uso antes de los ensayos.',
              'Las latencias incluyen el flujo completo de consulta y excluyen descarga y arranque.']
    report = {'modelo_candidato': args.model_name,
              'catalogos': digests, 'metricas': metrics, 'casos': comparisons,
              'observaciones': notes, 'limites': limits}
    if args.variant == 'qwen3b':
        report['modelo_3b'] = 'Qwen/Qwen2.5-3B-Instruct-GGUF / Q4_K_M'
    (args.candidate / (args.report_name + '.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    esc = lambda value: html.escape(str(value))
    parts = [f'<!doctype html><html lang="es"><meta charset="utf-8"><title>Evaluación {esc(args.model_name)}</title>',
             '<style>body{font:16px system-ui;max-width:1500px;margin:36px auto;padding:0 24px;color:#172438}table{border-collapse:collapse;width:100%;margin:24px 0}td,th{padding:10px;border:1px solid #d6dce4;text-align:left;vertical-align:top}th{background:#edf2f7}.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}details{margin:16px 0}@media(max-width:950px){.cols{grid-template-columns:1fr}}</style>',
             f'<h1>{esc(args.model_name)} frente a los modelos de referencia</h1>',
             '<p>Mismos seis casos, catálogo real y código del agente. llama.cpp CPU + OpenBLAS, contexto de 8192 tokens, un slot, 8 hilos de generación y 4 de prefill. Respuestas obtenidas mediante el cliente y el validador del Backend, sin guardar chats.</p>',
             '<table><tr><th>Modelo</th><th>Fase</th><th>Contratos válidos</th><th>Expectativas cumplidas</th><th>Inferencias</th><th>Consultas (s)</th><th>RSS máximo (MiB)</th></tr>']
    for label, m in metrics.items():
        parts.append(f'<tr><td>{label}</td><td>{esc(m["fase"])}</td><td>{m["contratos_validos"]}/{m["casos"]}</td><td>{m["cumplen_expectativas"]}/{m["casos"]}</td><td>{m["inferencias"]}</td><td>{m.get("consultas_segundos", "pendiente")}</td><td>{m["rss_modelo_max_mib"]}</td></tr>')
    parts.append('</table><h2>Coincidencias del candidato</h2><table><tr><th>Caso</th>' + ''.join(f'<th>Respecto a {esc(label)}</th>' for label in references) + '</tr>')
    for c in comparisons:
        parts.append(f'<tr><td>{esc(c["caso"])}</td>' + ''.join(f'<td><pre>{esc(json.dumps(c[comparison_key][label], ensure_ascii=False, indent=2))}</pre></td>' for label in references) + '</tr>')
    parts.append('</table>')
    if notes:
        parts.append('<h2>Interpretación de los resultados</h2><ul>' + ''.join(f'<li>{esc(note)}</li>' for note in notes) + '</ul>')
    for c in comparisons:
        parts.append(f'<h2>{esc(c["caso"])}</h2><p>{esc(c["prompt"])}</p><div class="cols">')
        for label, r in c['resultados'].items():
            parts.append(f'<section><h3>{label}</h3><p>{r.get("segundos", "pendiente")} s</p><pre>{esc(json.dumps(r.get("respuesta", r), ensure_ascii=False, indent=2))}</pre><details><summary>Análisis completo</summary><pre>{esc(json.dumps(r.get("analisis", {}), ensure_ascii=False, indent=2))}</pre></details></section>')
        parts.append('</div>')
    parts.append('<h2>Alcance</h2><ul>' + ''.join(f'<li>{esc(limit)}</li>' for limit in limits) + '</ul></html>')
    (args.candidate / (args.report_name + '.html')).write_text('\n'.join(parts))
    print(json.dumps({'metricas': metrics, 'casos': [{k:v for k,v in c.items() if k != 'resultados'} for c in comparisons]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
