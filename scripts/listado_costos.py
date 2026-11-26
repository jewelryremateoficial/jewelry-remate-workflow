#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Listado en Excel del costo promedio por SKU (Reyna, 26 nov 2026).

"un listado de todos los SKU que manejamos en Shopify, su historial de compra, y ver el
costo promedio hasta ahorita y detectar cuales si tienen costo promedio y cuales no,
para analizarlo y despues tomar accion y cambiarlos en Shopify".

Sale de lo que deja scripts/build_costos.py en .scratch/costo_listado.json (mismas reglas
que costos.html), asi que se corre DESPUES de build_costos.py:

    python3 scripts/listado_costos.py   ->   informes/COSTO_PROMEDIO_POR_SKU_<fecha>.xlsx

Es una FOTO: los numeros van escritos, no como formulas, porque salen de las tablas de
precios y de Shopify, que no viven en el archivo.
"""
import json, os, re, collections, unicodedata, datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open(os.path.join(REPO, '.scratch', 'costo_listado.json')))
F = D['filas']
HOY = datetime.date.fromisoformat(D['corte'])
MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
CORTE = '%d %s %d' % (HOY.day, MES[HOY.month - 1], HOY.year)
TOL_PCT, TOL_MXN = 0.03, 2.0

FONT = 'Arial'
f_n = Font(name=FONT, size=10)
f_b = Font(name=FONT, size=10, bold=True)
f_h = Font(name=FONT, size=10, bold=True, color='FFFFFF')
f_t = Font(name=FONT, size=14, bold=True)
f_g = Font(name=FONT, size=10, color='6B7285')
H_FILL = PatternFill('solid', fgColor='141A33')
FILL = {'si': PatternFill('solid', fgColor='E8F5EE'), 'no': PatternFill('solid', fgColor='FDF3E0'),
        'vacio': PatternFill('solid', fgColor='FDECEA'), 'nada': PatternFill('solid', fgColor='F0F1F5')}
LINE = Border(bottom=Side(style='thin', color='E4E7F0'))
MXN, USD, PCT, ENT = '"$"#,##0.00', '"US$"#,##0.00', '0.0%;-0.0%;-', '#,##0'


def norm(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFD', (s or '').upper())
                  .encode('ascii', 'ignore').decode()).strip()


def clasifica(r):
    """(tiene el promedio?, situacion, clave de color, que hacer)"""
    h, cs, pm = r['h'], r['cs'], r['pm']
    if pm is not None:
        if cs is None:
            return 'NO', 'Shopify no trae costo', 'vacio', 'Poner el promedio'
        if r['e'] == 'ok':
            return 'SÍ', 'Tiene el costo promedio', 'si', ''
        return 'NO', 'Shopify trae otro costo', 'no', 'Cambiar al promedio'
    if not r['k']:
        mot = 'La variante no tiene SKU'
    elif not h:
        mot = 'No aparece en ninguna orden de compra'
    elif any(x[5] == 0 for x in h):
        mot = 'Solo viene en una orden que sigue en camino'
    elif any(x[5] == 2 for x in h):
        mot = 'Su única compra no llegó (rojo en la ODC)'
    else:
        mot = 'Sus compras vienen a $0 en la tabla de precios'
    return ('NO SE PUEDE', 'Sin promedio · ' + mot + (' · Shopify sin costo' if cs is None else ''),
            'vacio' if cs is None else 'nada', 'Falta el dato de compra' if cs is None else 'Revisar de dónde salió su costo')


def hoja(wb, titulo, cab, anchos, filas, fmt=None, color_col=None, wrap=()):
    ws = wb.create_sheet(titulo)
    for j, c in enumerate(cab, 1):
        x = ws.cell(row=1, column=j, value=c)
        x.font, x.fill = f_h, H_FILL
        x.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = anchos[j - 1]
    ws.row_dimensions[1].height = 42
    for i, (fila, col) in enumerate(filas, 2):
        for j, v in enumerate(fila, 1):
            x = ws.cell(row=i, column=j, value=v)
            x.font, x.border = f_n, LINE
            if fmt and fmt.get(j) and v is not None:
                x.number_format = fmt[j]
            if j in wrap:
                x.alignment = Alignment(wrap_text=True, vertical='top')
        if color_col and col:
            ws.cell(row=i, column=color_col).fill = FILL[col]
            ws.cell(row=i, column=color_col).font = f_b
    ws.freeze_panes = 'E2' if len(cab) > 8 else 'A2'
    if filas:
        ws.auto_filter.ref = 'A1:%s%d' % (get_column_letter(len(cab)), len(filas) + 1)
    return ws


dup = collections.Counter(r['k'] for r in F if r['k'])
todos, cambiar, sinprom, historial = [], [], [], []
cnt = collections.Counter(); cnt_prov = collections.defaultdict(collections.Counter)
orden_sit = {'vacio': 0, 'no': 1, 'nada': 2, 'si': 3}
for r in F:
    tiene, sit, col, hacer = clasifica(r)
    r['_c'] = (tiene, sit, col, hacer)
F.sort(key=lambda r: (0 if r['st'] else 1, {'NO': 0, 'NO SE PUEDE': 1, 'SÍ': 2}[r['_c'][0]], r['pr'], r['p'], r['v']))
for r in F:
    tiene, sit, col, hacer = r['_c']
    h, cs, pm = r['h'], r['cs'], r['pm']
    comp = [x for x in h if x[5] == 1 and x[3] > 0]
    cam = [x for x in h if x[5] == 0]
    pz = sum(x[2] for x in comp)
    dif = round(cs - pm, 2) if (cs is not None and pm is not None) else None
    txt = ' | '.join('%s: %d pz a $%.2f%s' % (x[0], x[2], x[3], '' if x[5] == 1 else (' (no llegó)' if x[5] == 2 else ' (en camino)'))
                     for x in h)
    est_cam = round(sum(x[3] * x[2] for x in cam) / sum(x[2] for x in cam), 2) if cam and sum(x[2] for x in cam) else None
    nota = 'SKU repetido en %d variantes' % dup[r['k']] if r['k'] and dup[r['k']] > 1 else ''
    base = [r['pr'], r['p'], r['v'], r['k'] or '', 'Activo' if r['st'] else 'No activo', r['q']]
    todos.append((base + [cs, len(comp) or None, pz or None, pm,
                          min(x[3] for x in comp) if comp else None, max(x[3] for x in comp) if comp else None,
                          r['ul'][0] if r['ul'] else None, r['ul'][1] if r['ul'] else None,
                          dif, (dif / pm) if dif is not None else None, tiene, sit, pm, est_cam, txt, nota], col))
    if r['st']:
        cnt[sit] += 1; cnt_prov[r['pr'] or '(sin proveedor)'][tiene] += 1
    if tiene == 'NO':
        cambiar.append((base + [cs, pm, dif, (dif / pm) if dif is not None else None, len(comp), pz, hacer, r['iid'], txt], col))
    if tiene == 'NO SE PUEDE':
        sinprom.append((base + [cs, sit.replace('Sin promedio · ', ''), est_cam,
                                ', '.join(sorted({x[0] for x in cam})) or None, r['iid']], col))
    ant = None
    for x in h:
        var = (x[4] / ant - 1) if (ant and x[4] > 0) else None
        historial.append(([r['pr'], r['p'], r['v'], r['k'], x[0], datetime.date.fromisoformat(x[1]), x[2], x[4], x[3],
                           'Sí' if (x[5] == 1 and x[3] > 0) else ('No · sigue en camino (aduana estimada)' if x[5] == 0 else
                                                                  ('No · no llegó' if x[5] == 2 else 'No · viene a $0')),
                           var], None))
        if x[4] > 0:
            ant = x[4]
cambiar.sort(key=lambda t: (0 if t[0][4] == 'Activo' else 1, 0 if t[0][6] is None else 1, -abs(t[0][8] or 0) * max(t[0][5], 0), -abs(t[0][8] or 0)))
sinprom.sort(key=lambda t: (0 if t[0][4] == 'Activo' else 1, t[0][7], -t[0][5]))

byname = collections.defaultdict(list)
for r in F:
    byname[norm(r['p'])].append(r)
sin_asig = []
for x in sorted(D['sin_asignar'], key=lambda x: (x['f'], x['o'], x['p'])):
    por = x['por']
    if x['k'] and re.fullmatch(r'[A-Za-zÁÉÍÓÚÑáéíóúñ ]+', x['k']) and x['k'].upper() == x['k']:
        por = 'en la columna del SKU viene un nombre, no un SKU'
    cand = byname.get(norm(x['p']), [])
    sug = ' | '.join('%s (%s)' % (c['k'] or 'sin SKU', c['v'] or 'única') for c in cand[:4])
    sin_asig.append(([x['o'], datetime.date.fromisoformat(x['f']), x['p'], x['v'], x['k'], x['q'], x['usd'], x['m'],
                      por[0].upper() + por[1:], sug or None], None))

wb = Workbook(); wb.remove(wb.active)

# ---------- Resumen ----------
ws = wb.create_sheet('Resumen')
ws.column_dimensions['A'].width = 62
for c in 'BCDE':
    ws.column_dimensions[c].width = 17
act = [r for r in F if r['st']]
A = lambda t: sum(1 for r in act if r['_c'][0] == t)
ws['A1'] = 'Costo promedio por SKU · Jewelry Remate MX'; ws['A1'].font = f_t
ws['A2'] = 'Foto al %s · %d variantes en Shopify (%d activas) · %d órdenes de compra de la tabla de precios' % (
    CORTE, len(F), len(act), D['ordenes']); ws['A2'].font = f_g
fila = 4
def titulo(t):
    global fila
    for j, c in enumerate(t, 1):
        x = ws.cell(row=fila, column=j, value=c); x.font, x.fill = f_h, H_FILL
        x.alignment = Alignment(horizontal='left' if j == 1 else 'center', wrap_text=True)
    fila += 1
def ren(vals, bold=False, fill=None, fmt=ENT):
    global fila
    for j, v in enumerate(vals, 1):
        x = ws.cell(row=fila, column=j, value=v); x.font = f_b if bold else f_n; x.border = LINE
        if j > 1 and isinstance(v, (int, float)):
            x.number_format = fmt; x.alignment = Alignment(horizontal='right')
        if fill and j == 1:
            x.fill = FILL[fill]
    fila += 1
titulo(['Variantes ACTIVAS: ¿tienen el costo promedio en Shopify?', 'Variantes', 'Con stock', 'Piezas en stock'])
def grupo(nombre, pred, fill, bold=False):
    g = [r for r in act if pred(r)]
    ren([nombre, len(g), sum(1 for r in g if r['q'] > 0), sum(max(r['q'], 0) for r in g)], bold, fill)
grupo('SÍ · Shopify ya trae el costo promedio (dentro de 3% o de $2)', lambda r: r['_c'][0] == 'SÍ', 'si', True)
grupo('NO · hay promedio y Shopify trae otro costo', lambda r: r['_c'][1] == 'Shopify trae otro costo', 'no', True)
grupo('NO · hay promedio y Shopify está vacío', lambda r: r['_c'][1] == 'Shopify no trae costo', 'vacio', True)
grupo('NO SE PUEDE PROMEDIAR · no hay compra completa de ese SKU', lambda r: r['_c'][0] == 'NO SE PUEDE', 'nada', True)
motivos = collections.Counter(r['_c'][1].replace('Sin promedio · ', '') for r in act if r['_c'][0] == 'NO SE PUEDE')
for m, n in motivos.most_common():
    g = [r for r in act if r['_c'][1] == 'Sin promedio · ' + m]
    ren(['        ' + m, n, sum(1 for r in g if r['q'] > 0), sum(max(r['q'], 0) for r in g)])
ren(['Total de variantes activas', len(act), sum(1 for r in act if r['q'] > 0), sum(max(r['q'], 0) for r in act)], True)
fila += 1
titulo(['Por proveedor (variantes activas)', 'SÍ lo tienen', 'NO lo tienen', 'No se puede promediar', 'Total'])
for p, c in sorted(cnt_prov.items(), key=lambda t: -sum(t[1].values())):
    ren([p, c['SÍ'], c['NO'], c['NO SE PUEDE'], sum(c.values())])
fila += 1
no = [r for r in act if r['_c'][0] == 'NO' and r['cs'] is not None]
abajo = [r for r in no if r['cs'] < r['pm']]; arriba = [r for r in no if r['cs'] > r['pm']]
titulo(['De los que traen otro costo', 'Variantes', 'Diferencia promedio por pieza', 'Efecto en el stock de hoy'])
ren(['Shopify trae MENOS de lo que costaron (el margen se ve mejor de lo que es)', len(abajo),
     sum(r['pm'] - r['cs'] for r in abajo) / len(abajo) if abajo else 0,
     sum((r['pm'] - r['cs']) * max(r['q'], 0) for r in abajo)], fmt=MXN)
ren(['Shopify trae MÁS de lo que costaron', len(arriba),
     sum(r['cs'] - r['pm'] for r in arriba) / len(arriba) if arriba else 0,
     sum((r['cs'] - r['pm']) * max(r['q'], 0) for r in arriba)], fmt=MXN)
for rr in (fila - 2, fila - 1):
    ws.cell(row=rr, column=2).number_format = ENT
fila += 1
titulo(['Compras que no se pudieron colgar de ningún SKU de Shopify', 'Renglones', 'Piezas'])
for m, n in collections.Counter(t[0][8] for t in sin_asig).most_common():
    ren([m, n, sum(t[0][5] for t in sin_asig if t[0][8] == m)])
fila += 1
titulo(['Cómo se sacó cada número'])
for t in [
    'Costo de cada compra: el mismo de la tabla de precios. Producto + su parte del envío + comisión de Alibaba, a tipo de cambio 20, más su parte del Shop and Cross, por pieza.',
    'Costo promedio: todas las compras de ese SKU, pesado por piezas (una compra de 20 piezas pesa el doble que una de 10).',
    'Solo promedian órdenes que ya llegaron completas. Las que siguen en camino (%s) traen la aduana estimada: salen en el historial, pero no entran al promedio.' % ', '.join(D['en_camino']),
    'Tampoco promedian los renglones en rojo de la ODC (no llegaron) ni los que vienen a $0.',
    '"Tiene el costo promedio" = el costo de Shopify está dentro de 3% o de $2 del promedio. Fuera de eso se marca NO.',
    'El cruce es por SKU exacto. Un renglón de compra sin SKU, o con un SKU que ya no existe en Shopify, no se puede colgar de ningún producto: están en la hoja "Compras sin asignar".',
    'Costo en Shopify = el "Costo por artículo" de cada variante, leído el %s. Fuente del historial: precios.html (tablas de precios) e INFORME DE INVERSION 2026.' % CORTE,
    'Hojas: "Todos los SKU" (el listado completo), "Historial de compras" (un renglón por cada compra de cada SKU), "Para cambiar en Shopify", "Sin promedio" y "Compras sin asignar".',
]:
    x = ws.cell(row=fila, column=1, value=t); x.font = f_n; x.alignment = Alignment(wrap_text=True, vertical='top')
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=5)
    ws.row_dimensions[fila].height = 30
    fila += 1

# ---------- Todos los SKU ----------
hoja(wb, 'Todos los SKU',
     ['Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock', 'Costo en Shopify (MXN)', 'Compras que promedian',
      'Piezas compradas', 'COSTO PROMEDIO (MXN)', 'Compra más barata', 'Compra más cara', 'Última orden que llegó',
      'Costo de esa orden', 'Diferencia (Shopify − promedio)', 'Diferencia %', '¿Tiene el costo promedio?', 'Situación',
      'Costo a poner en Shopify', 'Costo estimado de lo que viene en camino', 'Historial de compras', 'Nota'],
     [14, 40, 26, 17, 10, 8, 13, 10, 10, 14, 12, 12, 17, 12, 13, 10, 13, 46, 13, 14, 90, 22],
     todos, {7: MXN, 10: MXN, 11: MXN, 12: MXN, 14: MXN, 15: MXN, 16: PCT, 19: MXN, 20: MXN, 6: ENT}, 17)
# ---------- Historial ----------
hoja(wb, 'Historial de compras',
     ['Proveedor', 'Producto', 'Variante', 'SKU', 'Orden de compra', 'Fecha de la orden', 'Piezas', 'Costo US por pieza',
      'Costo por pieza MXN (ya con envío, comisión y aduana)', '¿Entra al promedio?', 'Cambio del precio US contra la compra anterior'],
     [14, 40, 26, 17, 24, 12, 8, 12, 18, 34, 16],
     historial, {6: 'dd/mm/yyyy', 8: USD, 9: MXN, 11: PCT})
# ---------- Para cambiar ----------
hoja(wb, 'Para cambiar en Shopify',
     ['Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock', 'Costo HOY en Shopify', 'COSTO NUEVO (promedio)',
      'Diferencia (Shopify − promedio)', 'Diferencia %', 'Compras que promedian', 'Piezas compradas', 'Qué hacer',
      'ID de inventario en Shopify', 'Historial de compras'],
     [14, 40, 26, 17, 10, 8, 13, 14, 13, 10, 10, 10, 20, 44, 90],
     cambiar, {7: MXN, 8: MXN, 9: MXN, 10: PCT}, 13)
# ---------- Sin promedio ----------
hoja(wb, 'Sin promedio',
     ['Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock', 'Costo HOY en Shopify', 'Por qué no se puede promediar',
      'Costo estimado de lo que viene en camino', 'Orden en camino', 'ID de inventario en Shopify'],
     [14, 40, 26, 17, 10, 8, 13, 58, 16, 28, 44],
     sinprom, {7: MXN, 9: MXN}, 8)
# ---------- Compras sin asignar ----------
hoja(wb, 'Compras sin asignar',
     ['Orden de compra', 'Fecha', 'Producto (como viene en la tabla)', 'Variante', 'SKU que trae la tabla', 'Piezas',
      'Costo US por pieza', 'Costo por pieza MXN', 'Por qué no se pudo asignar', 'SKU de Shopify con ese mismo nombre (para corregir)'],
     [24, 12, 42, 22, 20, 8, 12, 14, 46, 80],
     sin_asig, {2: 'dd/mm/yyyy', 7: USD, 8: MXN})

out = os.path.join(REPO, 'informes', 'COSTO_PROMEDIO_POR_SKU_%d%s%d.xlsx' % (HOY.day, MES[HOY.month - 1], HOY.year))
wb.save(out)
print(out)
print('variantes %d | activas %d | SI %d | NO %d | no se puede %d' % (len(F), len(act), A('SÍ'), A('NO'), A('NO SE PUEDE')))
for s, n in cnt.most_common():
    print('   %5d  %s' % (n, s))
print('historial %d renglones | para cambiar %d | sin promedio %d | compras sin asignar %d' % (
    len(historial), len(cambiar), len(sinprom), len(sin_asig)))
