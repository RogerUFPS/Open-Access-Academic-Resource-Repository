"""Genera comparación JSON/HTML de los resultados reales de cpu_compare.py."""
import argparse
import html
import json
from pathlib import Path


def rows(path):
    if not path.exists():
        return []
    result = []
    for line in path.read_text().splitlines():
        try:
            result.append(json.loads(line))
        except ValueError:
            pass
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    folder = args.directory
    state = json.loads((folder / 'estado.json').read_text())
    samples = rows(folder / 'recursos.jsonl')
    results, metrics, digests = {}, {}, {}
    for variant in ('q4', 'q8'):
        recorded = rows(folder / f'{variant}-respuestas.jsonl')
        results[variant] = {r['caso']: r for r in recorded if 'caso' in r}
        digests[variant] = next((r['catalog_digest'] for r in recorded if r.get('evento') == 'inicio'), None)
        readings = [r for r in samples if r['variante'] == variant and r['fase'] in ('arranque', 'consultas')]
        baseline = state['resultados'].get(variant, {}).get('memoria_inicial', {}).get('swap_usada_mb')
        metrics[variant] = {
            **state['resultados'].get(variant, {}),
            'rss_modelo_max_mb': max((r.get('modelo_rss_mb', 0) for r in readings), default=0),
            'swap_host_inicial_mb': baseline,
            'swap_host_max_mb': max((r['swap_usada_mb'] for r in readings), default=0),
            'casos_registrados': len(results[variant]),
            'contratos_validos': sum(r.get('contrato_valido', False) for r in results[variant].values()),
            'inferencias_segundos_max': max((i.get('segundos', 0) for r in results[variant].values()
                for i in r.get('analisis', {}).get('inferencias', [])), default=0),
            'casos_correctos': sum(r.get('correcto', False) for r in results[variant].values())}
    comparisons = []
    order = list(dict.fromkeys([*results['q4'], *results['q8']]))
    for key in order:
        left, right = results['q4'].get(key, {}), results['q8'].get(key, {})
        def programs(row):
            return [p['id'] for p in row.get('respuesta', {}).get('programas_seleccionados', [])]
        def searches(row):
            return [(s['plataforma_id'], s['cadena']) for s in row.get('respuesta', {}).get('busquedas', [])]
        comparisons.append({'caso': key, 'prompt': left.get('prompt', right.get('prompt')),
            'ambas_respuestas_disponibles': 'respuesta' in left and 'respuesta' in right,
            'respuesta_publica_identica': left.get('respuesta') == right.get('respuesta') if 'respuesta' in left and 'respuesta' in right else None,
            'programas_identicos': programs(left) == programs(right) if 'respuesta' in left and 'respuesta' in right else None,
            'cadenas_identicas': searches(left) == searches(right) if 'respuesta' in left and 'respuesta' in right else None,
            'q4': left, 'q8': right})
    observations = json.loads((folder / 'observaciones.json').read_text()) if (folder / 'observaciones.json').exists() else []
    hardware = json.loads((folder / 'hardware.json').read_text()) if (folder / 'hardware.json').exists() else {}
    report = {'hardware': hardware, 'observaciones': observations, 'estado': state['fase'], 'catalogos': digests, 'metricas': metrics, 'casos': comparisons,
              'limites': ['Una ejecución por cuantización, con seis casos; no demuestra equivalencia general.',
                          'No incluye una ejecución paralela de referencia con vLLM; no demuestra identidad con sus respuestas anteriores.',
                          'Los tiempos por consulta excluyen descarga y arranque.',
                          'La swap medida corresponde al host completo y ya estaba en uso antes del ensayo.',
                          'RSS incluye las páginas residentes de los pesos mapeados; muestreo cada 5 segundos.',
                          'Las comprobaciones validan contrato, estado esperado, catálogo y seguimiento; no sustituyen una revisión académica.']}
    (folder / 'comparacion.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    esc = lambda value: html.escape(str(value))
    parts = ['<!doctype html><html lang="es"><meta charset="utf-8"><title>Qwen3-8B CPU: Q4 y Q8</title>',
        '<style>body{font:16px system-ui;max-width:1300px;margin:40px auto;padding:0 24px;color:#172438}table{border-collapse:collapse;width:100%;margin:24px 0}th,td{padding:12px;text-align:left;border:1px solid #d6dce4;vertical-align:top}th{background:#edf2f7}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}details{margin:16px 0}small{color:#536174}.cols{display:grid;grid-template-columns:1fr 1fr;gap:24px}@media(max-width:800px){.cols{grid-template-columns:1fr}}</style>',
        '<h1>Qwen3-8B en CPU: Q4_K_M frente a Q8_0</h1>',
        '<p>Mismo modelo de 8B, imagen llama.cpp + OpenBLAS, catálogo, prompts, contexto de 8192 tokens, un slot y casos. Inferencia secuencial mediante el cliente y el validador del Backend, sin guardar chats.</p>',
        f'<p>Equipo: {esc(hardware.get("cpu", "no registrado"))}; RAM {esc(hardware.get("ram_total_mib", "—"))} MiB; swap {esc(hardware.get("swap_total_mib", "—"))} MiB. Hilos de generación / prefill: {esc(hardware.get("hilos_generacion", "—"))} / {esc(hardware.get("hilos_prefill", "—"))}.</p>',
        f'<p>Estado: <strong>{esc(state["fase"])}</strong>. Catálogo: <small>{esc(digests)}</small>.</p>',
        '<table><tr><th>Cuantización</th><th>Contratos válidos</th><th>Cumplen comprobaciones</th><th>RSS máximo modelo (MiB)</th><th>Swap inicial / máxima host (MiB)</th><th>Arranque (s)</th><th>Total consultas (s)</th></tr>']
    for variant in ('q4', 'q8'):
        m = metrics[variant]
        parts.append(f'<tr><td>{variant.upper()}</td><td>{m["contratos_validos"]}/{m["casos_registrados"]}</td><td>{m["casos_correctos"]}/{m["casos_registrados"]}</td><td>{m["rss_modelo_max_mb"]}</td><td>{m["swap_host_inicial_mb"]} / {m["swap_host_max_mb"]}</td><td>{m.get("arranque_segundos", "pendiente")}</td><td>{m.get("consultas_segundos", "pendiente")}</td></tr>')
    parts.append('</table><table><tr><th>Caso</th><th>Estado Q4 / Q8</th><th>Segundos Q4 / Q8</th><th>Mismos programas</th><th>Mismas cadenas</th></tr>')
    for row in comparisons:
        left, right = row['q4'], row['q8']
        status = lambda r: r.get('respuesta', {}).get('estado', r.get('error', 'pendiente'))
        parts.append(f'<tr><td>{esc(row["caso"])}</td><td>{esc(status(left))} / {esc(status(right))}</td><td>{left.get("segundos", "—")} / {right.get("segundos", "—")}</td><td>{esc(row["programas_identicos"])}</td><td>{esc(row["cadenas_identicas"])}</td></tr>')
    parts.append('</table>')
    for row in comparisons:
        parts.append(f'<h2>{esc(row["caso"])}</h2><p>{esc(row["prompt"])}</p><div class="cols">')
        for variant in ('q4', 'q8'):
            result = row[variant]
            parts.append(f'<section><h3>{variant.upper()}</h3><pre>{esc(json.dumps(result.get("respuesta", result), ensure_ascii=False, indent=2))}</pre><details><summary>Análisis completo</summary><pre>{esc(json.dumps(result.get("analisis", {}), ensure_ascii=False, indent=2))}</pre></details></section>')
        parts.append('</div>')
    if observations:
        parts.append('<h2>Observaciones de dominio</h2><ul>' + ''.join(f'<li>{esc(o["descripcion"])}</li>' for o in observations) + '</ul>')
    parts.append('<h2>Alcance</h2><ul>' + ''.join(f'<li>{esc(s)}</li>' for s in report['limites']) + '</ul></html>')
    (folder / 'comparacion.html').write_text('\n'.join(parts))
    print(json.dumps({'metricas': metrics, 'casos': [{k:v for k,v in c.items() if k not in ('q4','q8')} for c in comparisons]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
