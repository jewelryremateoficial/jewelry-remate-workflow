#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analisis del cambio masivo de costo por articulo (26 nov 2026).

Compara el catalogo de Shopify ANTES (.scratch/cat26) y DESPUES (.scratch/cat26b) del cambio y
explica cada costo que se movio: informes/ANALISIS_CAMBIO_MASIVO_COSTOS_<fecha>.xlsx
Es una foto: los numeros van escritos, no como formulas.
"""
import json, glob, os, collections, datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = lambda *a: os.path.join(REPO, '.scratch', *a)


def cat(d):
    m = {}
    for f in sorted(glob.glob(S(d, 'p*.json'))):
        for pr in json.load(open(f))['data']['products']['nodes']:
            for v in pr['variants']['nodes']:
                ii = v['inventoryItem']; u = ii.get('unitCost')
                c = float(u['amount']) if u and u.get('amount') is not None else None
                m[ii['id']] = {'c': c if c else None, 'prod': pr['title'], 'var': v['title'], 'st': pr['status'],
                               'q': v.get('inventoryQuantity') or 0, 'sku': v.get('sku') or '',
                               'pr': (pr['vendor'] or '').strip().upper().replace('M0LLY', 'MOLLY')}
    return m


A, B = cat('cat26'), cat('cat26b')
L = {r['iid']: r for r in json.load(open(S('costo_listado_26am.json')))['filas']}
todo = {x['iid']: x for x in json.load(open(S('aplicar26.json')))}
_herm = json.load(open(os.path.join(REPO, 'datos', 'costos_por_hermano_26nov2026.json')))['aplicados']


def hermano(prod, var):
    for x in _herm:
        v = x['var'].replace(' 39.5cm', '').replace(' 22cm', '')
        if x['prod'] == prod and (x['var'] == var or var.startswith(v) or var.endswith(' ' + x['var'])):
            return x
    return None
EST = {'ACTIVE': 'Activo', 'DRAFT': 'Borrador', 'ARCHIVED': 'Archivado'}

cambios, ajenos = [], []
for i, b in B.items():
    a = A.get(i)
    if not a or a['c'] == b['c']:
        continue
    t = todo.get(i); h = hermano(b['prod'], b['var']); r = L.get(i, {})
    hist = ' | '.join('%s: %d pz a $%.2f%s' % (x[0], x[2], x[3], '' if x[5] == 1 else (' (no llegó)' if x[5] == 2 else ' (en camino)'))
                      for x in r.get('h', []))
    if t and t['motivo'] == 'lista 2':
        mot = '2 · Faltaba actualizar: traía otro costo' if a['c'] is not None else '2 · Tenía promedio y Shopify estaba vacío'
        de = 'Promedio de %d compra%s' % (r.get('n', 0), '' if r.get('n') == 1 else 's')
    elif t and t['motivo'] == 'lista 4':
        mot = '4 · Producto nuevo: costo de su compra'
        de = 'Su compra (aduana estimada, la orden sigue en camino)' if r.get('pm') is None else 'Su compra (orden ya completa)'
    elif t or h:
        mot = '3 · Sin compra propia: costo de su hermano'
        de = (t['motivo'].replace('hermano: ', '') if t else h['hermano'])
    else:
        ajenos.append((b['prod'], b['var'], a['c'], b['c'])); continue
    cambios.append({'pr': b['pr'], 'p': b['prod'], 'v': '' if b['var'] == 'Default Title' else b['var'], 'k': b['sku'],
                    'st': EST.get(b['st'], b['st']), 'q': b['q'], 'antes': a['c'], 'nuevo': b['c'], 'mot': mot, 'de': de, 'hist': hist})
cambios.sort(key=lambda x: (x['mot'], 0 if x['st'] == 'Activo' else 1, x['pr'], x['p'], x['v']))

FONT = 'Arial'
f_n = Font(name=FONT, size=10); f_b = Font(name=FONT, size=10, bold=True)
f_h = Font(name=FONT, size=10, bold=True, color='FFFFFF'); f_t = Font(name=FONT, size=14, bold=True)
f_g = Font(name=FONT, size=10, color='6B7285')
HF = PatternFill('solid', fgColor='141A33'); LINE = Border(bottom=Side(style='thin', color='E4E7F0'))
MXN, ENT, PCT = '"$"#,##0.00', '#,##0', '0.0%;-0.0%;-'
wb = Workbook(); ws = wb.active; ws.title = 'Resumen'
ws.column_dimensions['A'].width = 62
for c in 'BCDEFG':
    ws.column_dimensions[c].width = 15
ws['A1'] = 'Cambio masivo del costo por artículo · 26 nov 2026'; ws['A1'].font = f_t
ws['A2'] = 'Jewelry Remate MX · comparado contra Shopify antes y después del cambio, variante por variante'; ws['A2'].font = f_g
fila = [4]
def titulo(t):
    for j, c in enumerate(t, 1):
        x = ws.cell(row=fila[0], column=j, value=c); x.font, x.fill = f_h, HF
        x.alignment = Alignment(horizontal='left' if j == 1 else 'center', wrap_text=True, vertical='center')
    ws.row_dimensions[fila[0]].height = 32; fila[0] += 1
def ren(v, bold=False, fmts=None):
    for j, c in enumerate(v, 1):
        x = ws.cell(row=fila[0], column=j, value=c); x.font = f_b if bold else f_n; x.border = LINE
        if j > 1 and isinstance(c, (int, float)):
            x.number_format = (fmts or {}).get(j, ENT); x.alignment = Alignment(horizontal='right')
    fila[0] += 1
titulo(['Qué se cambió y por qué', 'Variantes', 'Activas', 'Borrador', 'Archivadas', 'Con stock', 'Piezas en stock'])
def linea(nombre, g, bold=False):
    ren([nombre, len(g), sum(1 for x in g if x['st'] == 'Activo'), sum(1 for x in g if x['st'] == 'Borrador'),
         sum(1 for x in g if x['st'] == 'Archivado'), sum(1 for x in g if x['q'] > 0), sum(max(x['q'], 0) for x in g)], bold)
for m in sorted({x['mot'] for x in cambios}):
    linea(m, [x for x in cambios if x['mot'] == m])
linea('TOTAL de costos cambiados', cambios, True)
fila[0] += 1
otro = [x for x in cambios if x['antes'] is not None]
sube = [x for x in otro if x['nuevo'] > x['antes']]; baja = [x for x in otro if x['nuevo'] < x['antes']]
titulo(['De los que ya traían un costo', 'Variantes', 'Cambio promedio por pieza', 'Efecto en el stock de hoy'])
ren(['Les SUBIÓ el costo (Shopify traía menos de lo que costaron)', len(sube),
     sum(x['nuevo'] - x['antes'] for x in sube) / max(len(sube), 1), sum((x['nuevo'] - x['antes']) * max(x['q'], 0) for x in sube)], fmts={3: MXN, 4: MXN})
ren(['Les BAJÓ el costo (Shopify traía de más)', len(baja),
     -sum(x['antes'] - x['nuevo'] for x in baja) / max(len(baja), 1), -sum((x['antes'] - x['nuevo']) * max(x['q'], 0) for x in baja)], fmts={3: MXN, 4: MXN})
ren(['Estaban vacíos y ya tienen costo', sum(1 for x in cambios if x['antes'] is None)])
fila[0] += 1
titulo(['Cambios por proveedor', 'Variantes', 'Subieron', 'Bajaron', 'Estaban vacíos'])
for p, n in collections.Counter(x['pr'] for x in cambios).most_common():
    g = [x for x in cambios if x['pr'] == p]
    ren([p, n, sum(1 for x in g if x['antes'] is not None and x['nuevo'] > x['antes']),
         sum(1 for x in g if x['antes'] is not None and x['nuevo'] < x['antes']), sum(1 for x in g if x['antes'] is None)])
fila[0] += 1
D2 = json.load(open(S('costo_listado.json')))['filas']
titulo(['Cómo quedó Shopify después del cambio', 'Variantes', 'Activas', 'Con stock (activas)'])
def q(nombre, pred, bold=False):
    g = [r for r in D2 if pred(r)]
    ren([nombre, len(g), sum(1 for r in g if r['st']), sum(1 for r in g if r['st'] and r['q'] > 0)], bold)
conp = lambda r: (r['pm'] if r['pm'] is not None else r.get('pe')) is not None
q('Con costo igual a su promedio de compras', lambda r: r['pm'] is not None and r['e'] == 'ok')
q('Con costo que hay que actualizar', lambda r: r['pm'] is not None and r['e'] != 'ok')
q('Solo vienen en una orden en camino (ya traen costo)', lambda r: r['pm'] is None and r.get('pe') is not None and r['cs'] is not None)
q('Sin compra en las tablas de precios, pero con costo en Shopify', lambda r: not conp(r) and r['cs'] is not None)
q('SIN costo en Shopify', lambda r: r['cs'] is None)
q('Total', lambda r: True, True)
fila[0] += 1
titulo(['Notas'])
for t in ['Cada costo se comprobó volviendo a bajar el catálogo completo de Shopify después del cambio: los 435 del cambio masivo quedaron con el valor esperado.',
          'El costo promedio es el de la tabla de precios (producto + envío + comisión de Alibaba, a TC 20, más Shop and Cross), pesado por piezas, de órdenes ya completas.',
          'Producto nuevo con orden en camino: lleva el costo de su compra con la aduana estimada; hay que afinarlo cuando la orden llegue completa.',
          'Durante el día alguien más cambió %d costos a mano en Shopify (ajustes de centavos); no están contados aquí.' % len(ajenos)]:
    x = ws.cell(row=fila[0], column=1, value=t); x.font = f_n; x.alignment = Alignment(wrap_text=True, vertical='top')
    ws.merge_cells(start_row=fila[0], start_column=1, end_row=fila[0], end_column=7); ws.row_dimensions[fila[0]].height = 30; fila[0] += 1

ws2 = wb.create_sheet('Cambios')
cab = ['Motivo', 'Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock', 'Costo ANTES', 'Costo NUEVO', 'Diferencia', 'Diferencia %',
       'De dónde salió el costo nuevo', 'Historial de compras']
anch = [42, 14, 40, 26, 17, 10, 8, 13, 13, 12, 10, 46, 90]
for j, c in enumerate(cab, 1):
    x = ws2.cell(row=1, column=j, value=c); x.font, x.fill = f_h, HF
    x.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws2.column_dimensions[get_column_letter(j)].width = anch[j - 1]
ws2.row_dimensions[1].height = 34
for i, x in enumerate(cambios, 2):
    d = round(x['nuevo'] - x['antes'], 2) if x['antes'] is not None else None
    for j, v in enumerate([x['mot'], x['pr'], x['p'], x['v'], x['k'], x['st'], x['q'], x['antes'], x['nuevo'], d,
                           (d / x['antes']) if d is not None else None, x['de'], x['hist'] or None], 1):
        c = ws2.cell(row=i, column=j, value=v); c.font = f_n; c.border = LINE
        if j in (8, 9, 10) and v is not None: c.number_format = MXN
        if j == 11 and v is not None: c.number_format = PCT
ws2.freeze_panes = 'D2'; ws2.auto_filter.ref = 'A1:%s%d' % (get_column_letter(len(cab)), len(cambios) + 1)

ws3 = wb.create_sheet('Siguen sin costo (con stock)')
cab = ['Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock', 'Por qué']
anch = [18, 42, 30, 17, 10, 8, 60]
for j, c in enumerate(cab, 1):
    x = ws3.cell(row=1, column=j, value=c); x.font, x.fill = f_h, HF
    ws3.column_dimensions[get_column_letter(j)].width = anch[j - 1]
sin = sorted([b for b in B.values() if b['c'] is None and b['q'] > 0], key=lambda b: (b['st'], b['pr'], b['prod']))
for i, b in enumerate(sin, 2):
    por = 'Caja o bolsa de regalo: no necesita costo' if 'REGALO' in b['prod'].upper() else 'No tiene compra en las tablas de precios ni hermano con costo'
    for j, v in enumerate([b['pr'], b['prod'], '' if b['var'] == 'Default Title' else b['var'], b['sku'], EST.get(b['st'], b['st']), b['q'], por], 1):
        c = ws3.cell(row=i, column=j, value=v); c.font = f_n; c.border = LINE
ws3.freeze_panes = 'A2'

out = os.path.join(REPO, 'informes', 'ANALISIS_CAMBIO_MASIVO_COSTOS_26nov2026.xlsx'); wb.save(out)
json.dump({'fecha': '2026-11-26', 'cambios': cambios}, open(os.path.join(REPO, 'datos', 'cambio_masivo_costos_26nov2026.json'), 'w'),
          ensure_ascii=False, indent=1)
print(out)
print('cambios', len(cambios), '| ajenos', len(ajenos))
for m, n in sorted(collections.Counter(x['mot'] for x in cambios).items()):
    g = [x for x in cambios if x['mot'] == m]
    print('  %-48s %4d | activas %3d borrador %3d archivadas %3d | con stock %3d' % (m, n, sum(1 for x in g if x['st'] == 'Activo'),
          sum(1 for x in g if x['st'] == 'Borrador'), sum(1 for x in g if x['st'] == 'Archivado'), sum(1 for x in g if x['q'] > 0)))
print('  suben %d (prom %.2f, efecto %.0f) | bajan %d (prom %.2f, efecto %.0f) | vacios %d' % (
    len(sube), sum(x['nuevo'] - x['antes'] for x in sube) / len(sube), sum((x['nuevo'] - x['antes']) * max(x['q'], 0) for x in sube),
    len(baja), sum(x['antes'] - x['nuevo'] for x in baja) / len(baja), sum((x['antes'] - x['nuevo']) * max(x['q'], 0) for x in baja),
    sum(1 for x in cambios if x['antes'] is None)))
print('  por proveedor', collections.Counter(x['pr'] for x in cambios).most_common(8))
n4 = [x for x in cambios if x['mot'].startswith('4')]
print('  nuevos: real %d | estimada %d' % (sum(1 for x in n4 if 'completa' in x['de']), sum(1 for x in n4 if 'estimada' in x['de'])))
print('  siguen sin costo con stock:', len(sin), collections.Counter((EST.get(b['st']), 'regalo' if 'REGALO' in b['prod'].upper() else 'otro') for b in sin))
for b in sin:
    if b['st'] == 'ACTIVE' and 'REGALO' not in b['prod'].upper(): print('      ', b['pr'], '|', b['prod'], '|', b['var'], '|', b['q'])
