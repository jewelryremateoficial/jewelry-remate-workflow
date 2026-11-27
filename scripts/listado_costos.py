#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Listado en Excel del costo promedio por SKU (Reyna, 26 nov 2026).

"un listado de todos los SKU que manejamos en Shopify, su historial de compra, y ver el
costo promedio hasta ahorita y detectar cuales si tienen costo promedio y cuales no,
para analizarlo y despues tomar accion y cambiarlos en Shopify".

Y lo quiere en cuatro listas (mismo dia):
  1. los que ya estan costeados con el costo promedio
  2. los que hace falta actualizar al costo promedio
  3. los que no tienen costo promedio
  4. los productos nuevos de las compras nuevas que ya estan dados de alta en Shopify:
     ponerles el costo aunque sea de una sola compra
y una hoja con lo que se cambiaria masivamente.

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



DIAS_NUEVA = 45      # "compras nuevas" = las que siguen en camino + las de los ultimos 45 dias
_corte = (HOY - datetime.timedelta(days=DIAS_NUEVA)).isoformat()
NUEVAS = set(D['en_camino']) | {x[0] for r in F for x in r['h'] if x[1] >= _corte}


def clasifica(r):
    """Deja en r: g (lista 1-4), prop (costo propuesto), ya (Shopify ya lo trae), mot, est (aduana estimada)."""
    h, cs = r['h'], r['cs']
    usable = [x for x in h if x[5] != 2 and x[3] > 0]
    prop = r['pm'] if r['pm'] is not None else r.get('pe')
    r['prop'] = prop
    r['est'] = r['pm'] is None and prop is not None
    r['ya'] = (cs is not None and prop is not None and
               (abs(cs - prop) <= TOL_MXN or abs(cs - prop) / prop <= TOL_PCT))
    r['mot'] = ''
    if prop is None:
        r['g'] = 3
        if not r['k']:
            r['mot'] = 'La variante no tiene SKU'
        elif not h:
            r['mot'] = 'No aparece en ninguna orden de compra'
        elif any(x[5] == 2 for x in h):
            r['mot'] = 'Su única compra no llegó (rojo en la ODC)'
        else:
            r['mot'] = 'Sus compras vienen a $0 en la tabla de precios'
    elif all(x[0] in NUEVAS for x in usable):
        r['g'] = 4
    else:
        r['g'] = 1 if r['ya'] else 2
    r['hacer'] = ('' if (r['ya'] or prop is None) else ('Poner el costo' if cs is None else 'Cambiar el costo'))
    # Ya trae un costo y lo unico que hay para compararlo es una orden en camino (aduana estimada):
    # no se le encima un estimado; se espera a que llegue la orden.
    r['espera'] = bool(r['g'] == 4 and r['est'] and cs is not None and not r['ya'])
    if r['espera']:
        r['hacer'] = 'Esperar a que llegue la orden'


def hist_txt(r):
    return ' | '.join('%s: %d pz a $%.2f%s%s' % (
        x[0], x[2], x[3], (' (ya llegó, aduana estimada)' if x[7] else '') if x[5] == 1 else (' (no llegó)' if x[5] == 2 else ' (en camino)'),
        ' (cruzada por nombre)' if x[6] else '') for x in r['h'])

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
_st = {v['iid']: v['status'] for v in json.load(open(os.path.join(REPO, '.scratch', 'costos_shopify.json')))}
EST = {'ACTIVE': 'Activo', 'DRAFT': 'Borrador', 'ARCHIVED': 'Archivado'}
for r in F:
    clasifica(r)
F.sort(key=lambda r: (0 if r['st'] else 1, r['pr'], r['p'], r['v']))
act = [r for r in F if r['st']]


def base(r):
    return [r['pr'], r['p'], r['v'], r['k'] or '', EST.get(_st.get(r['iid']), 'No activo'), r['q']]


def dif(r):
    return round(r['cs'] - r['prop'], 2) if (r['cs'] is not None and r['prop'] is not None) else None


def pct(r):
    d = dif(r)
    return (d / r['prop']) if d is not None else None


def comp(r):
    return [x for x in r['h'] if x[5] == 1 and x[3] > 0]


# ---- lista 1: ya costeados ----
L1 = [(base(r) + [r['cs'], r['prop'], dif(r), len(comp(r)), sum(x[2] for x in comp(r)), hist_txt(r)], 'si')
      for r in F if r['g'] == 1]
# ---- lista 2: falta actualizar ----
_l2 = sorted([r for r in F if r['g'] == 2],
             key=lambda r: (0 if r['st'] else 1, 0 if r['cs'] is None else 1, -abs(dif(r) or 0) * max(r['q'], 0), -abs(dif(r) or 0)))
L2 = [(base(r) + [r['cs'], r['prop'], dif(r), pct(r), len(comp(r)), sum(x[2] for x in comp(r)), r['hacer'], hist_txt(r)],
       'vacio' if r['cs'] is None else 'no') for r in _l2]
# ---- lista 3: sin costo promedio ----
_l3 = sorted([r for r in F if r['g'] == 3], key=lambda r: (0 if r['st'] else 1, 0 if r['cs'] is None else 1, r['mot'], -r['q']))
L3 = [(base(r) + [r['cs'], r['mot'], 'OUTLET' if 'OUTLET' in (r['v'] + ' ' + r['p']).upper() else '', hist_txt(r) or None],
       'vacio' if r['cs'] is None else 'nada') for r in _l3]
# ---- lista 4: productos nuevos de las compras nuevas ----
_l4 = sorted([r for r in F if r['g'] == 4], key=lambda r: (0 if r['st'] else 1, 1 if r['ya'] else 0, r['pr'], r['p'], r['v']))
L4 = []
for r in _l4:
    us = [x for x in r['h'] if x[5] != 2 and x[3] > 0]
    L4.append((base(r) + [r['cs'], r['prop'], dif(r), ', '.join(sorted({x[0] for x in us})), len(us), sum(x[2] for x in us),
                          'Estimada (la orden sigue en camino)' if r['est'] else 'Real (la orden ya llegó completa)',
                          'Por nombre: la ODC no trae SKU' if any(x[6] for x in us) else 'Por SKU',
                          'Ya lo tiene' if r['ya'] else r['hacer'], hist_txt(r)],
               'si' if r['ya'] else ('vacio' if r['cs'] is None else 'no')))
# ---- cambio masivo: lista 2 completa + lo pendiente de la lista 4 ----
_cm = [r for r in _l2] + [r for r in _l4 if not r['ya'] and not r['espera']]
_cm.sort(key=lambda r: (0 if r['st'] else 1, r['pr'], r['p'], r['v']))
CM = [(base(r) + [r['cs'], r['prop'], dif(r), 'Lista %d' % r['g'], r['hacer'] + (' (aduana estimada)' if r['est'] else ''), r['iid']],
       'vacio' if r['cs'] is None else 'no') for r in _cm]
# ---- todos + historial ----
NOM = {1: '1 · Ya costeado con el promedio', 2: '2 · Falta actualizar', 3: '3 · Sin costo promedio', 4: '4 · Producto nuevo de compra nueva'}
todos, historial = [], []
for r in F:
    c = comp(r)
    todos.append((base(r) + [r['cs'], len(c) or None, sum(x[2] for x in c) or None, r['prop'],
                             min(x[3] for x in c) if c else None, max(x[3] for x in c) if c else None,
                             r['ul'][0] if r['ul'] else None, r['ul'][1] if r['ul'] else None, dif(r), pct(r),
                             NOM[r['g']], ('Ya lo tiene' if r['ya'] else r['hacer']) or r['mot'], hist_txt(r) or None,
                             'SKU repetido en %d variantes' % dup[r['k']] if r['k'] and dup[r['k']] > 1 else None],
                  {1: 'si', 2: 'no', 3: 'nada', 4: 'si' if r['ya'] else 'no'}[r['g']]))
    ant = None
    for x in r['h']:
        var = (x[4] / ant - 1) if (ant and x[4] > 0) else None
        historial.append(([r['pr'], r['p'], r['v'], r['k'], x[0], datetime.date.fromisoformat(x[1]), x[2], x[4], x[3],
                           ('Sí · ya llegó (aduana estimada)' if x[7] else 'Sí') if (x[5] == 1 and x[3] > 0) else ('No · sigue en camino (aduana estimada)' if x[5] == 0 else
                                                                  ('No · no llegó' if x[5] == 2 else 'No · viene a $0')),
                           var, 'Por nombre' if x[6] else None], None))
        if x[4] > 0:
            ant = x[4]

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
ws.column_dimensions['A'].width = 66
for c in 'BCDE':
    ws.column_dimensions[c].width = 17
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
def cuenta(nombre, pred, fill=None, bold=False):
    g = [r for r in F if pred(r)]; a = [r for r in g if r['st']]
    ren([nombre, len(a), sum(1 for r in a if r['q'] > 0), sum(max(r['q'], 0) for r in a), len(g) - len(a)], bold, fill)
titulo(['Las cuatro listas', 'Variantes activas', 'Con stock', 'Piezas en stock', 'No activas'])
cuenta('1 · Ya costeados con el costo promedio', lambda r: r['g'] == 1, 'si', True)
cuenta('2 · Falta actualizar al costo promedio', lambda r: r['g'] == 2, 'no', True)
cuenta('        Shopify trae otro costo', lambda r: r['g'] == 2 and r['cs'] is not None)
cuenta('        Shopify está vacío', lambda r: r['g'] == 2 and r['cs'] is None)
cuenta('3 · No tienen costo promedio (no hay compra de dónde sacarlo)', lambda r: r['g'] == 3, 'nada', True)
for m in sorted({r['mot'] for r in F if r['g'] == 3}):
    cuenta('        %s · Shopify sí trae un costo' % m, lambda r, m=m: r['g'] == 3 and r['mot'] == m and r['cs'] is not None)
    cuenta('        %s · Shopify vacío' % m, lambda r, m=m: r['g'] == 3 and r['mot'] == m and r['cs'] is None)
cuenta('4 · Productos nuevos de las compras nuevas', lambda r: r['g'] == 4, 'vacio', True)
cuenta('        Ya traen su costo', lambda r: r['g'] == 4 and r['ya'])
cuenta('        Falta ponérselo (Shopify vacío)', lambda r: r['g'] == 4 and not r['ya'] and r['cs'] is None)
cuenta('        Traen otro costo y su orden sigue en camino: esperar', lambda r: r['g'] == 4 and not r['ya'] and r['cs'] is not None)
cuenta('Total', lambda r: True, None, True)
fila += 1
titulo(['Cambio masivo que se aplicaría en Shopify', 'Variantes activas', 'Con stock', 'Piezas en stock', 'No activas'])
cuenta('Lista 2 completa + los vacíos de la lista 4 (hoja "Cambio masivo")', lambda r: r in _cm, None, True)
fila += 1
titulo(['Por proveedor (variantes activas)', '1 Ya costeados', '2 Falta actualizar', '3 Sin promedio', '4 Nuevos'])
cp = collections.defaultdict(collections.Counter)
for r in act:
    cp[r['pr'] or '(sin proveedor)'][r['g']] += 1
for p, c in sorted(cp.items(), key=lambda t: -sum(t[1].values())):
    ren([p, c[1], c[2], c[3], c[4]])
fila += 1
titulo(['Compras que no se pudieron colgar de ningún SKU de Shopify', 'Renglones', 'Piezas'])
for m, n in collections.Counter(t[0][8] for t in sin_asig).most_common():
    ren([m, n, sum(t[0][5] for t in sin_asig if t[0][8] == m)])
fila += 1
titulo(['Cómo se sacó cada número'])
for t in [
    'Costo de cada compra: el mismo de la tabla de precios. Producto + su parte del envío + comisión de Alibaba, a tipo de cambio 20, más su parte del Shop and Cross, por pieza.',
    'Costo promedio: todas las compras de ese SKU, pesado por piezas (una compra de 20 piezas pesa el doble que una de 10). Con una sola compra, el promedio es el costo de esa compra.',
    'Promedia cada compra que YA LLEGÓ: en cuanto un producto entra (verde en la ODC y subido a Shopify) se promedia, aunque su orden no haya llegado completa. Mientras la orden no cierre (%s), ese renglón lleva la aduana estimada. Lo que sigue en camino sale en el historial, pero no promedia.' % ', '.join(D['en_camino']),
    'Lista 4, productos nuevos: SKU cuyas únicas compras están en las compras nuevas (%s). Se les pone el costo de esa compra aunque sea una sola; si la orden sigue en camino, lleva la aduana estimada y hay que afinarlo cuando llegue.' % ', '.join(sorted(NUEVAS)),
    'Producto nuevo que la ODC trae sin SKU: se cruzó por nombre solo cuando el nombre del renglón es idéntico al de un producto de Shopify con una sola variante (o con una variante que se llama igual). Va marcado "Por nombre".',
    'No promedian los renglones en rojo de la ODC (no llegaron) ni los que vienen a $0.',
    '"Ya costeado" = el costo de Shopify está dentro de 3% o de $2 del promedio.',
    'Costo en Shopify = el "Costo por artículo" de cada variante, leído el %s. Fuente del historial: precios.html (tablas de precios) e INFORME DE INVERSION 2026.' % CORTE,
]:
    x = ws.cell(row=fila, column=1, value=t); x.font = f_n; x.alignment = Alignment(wrap_text=True, vertical='top')
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=5)
    ws.row_dimensions[fila].height = 42
    fila += 1

B = ['Proveedor', 'Producto', 'Variante', 'SKU', 'Estatus', 'Stock']
BW = [14, 40, 26, 17, 10, 8]
hoja(wb, '1 Ya costeados', B + ['Costo en Shopify', 'COSTO PROMEDIO', 'Diferencia', 'Compras', 'Piezas compradas', 'Historial de compras'],
     BW + [13, 14, 11, 9, 10, 90], L1, {7: MXN, 8: MXN, 9: MXN}, 8)
hoja(wb, '2 Falta actualizar', B + ['Costo HOY en Shopify', 'COSTO PROMEDIO (el que debe llevar)', 'Diferencia (Shopify − promedio)',
                                    'Diferencia %', 'Compras', 'Piezas compradas', 'Qué hacer', 'Historial de compras'],
     BW + [13, 15, 13, 10, 9, 10, 18, 90], L2, {7: MXN, 8: MXN, 9: MXN, 10: PCT}, 13)
hoja(wb, '3 Sin costo promedio', B + ['Costo HOY en Shopify', 'Por qué no hay promedio', '¿Es OUTLET?', 'Compras que no cuentan'],
     BW + [13, 46, 10, 60], L3, {7: MXN}, 8)
hoja(wb, '4 Productos nuevos', B + ['Costo HOY en Shopify', 'COSTO DE SU COMPRA (el que debe llevar)', 'Diferencia', 'Orden de compra',
                                    'Compras', 'Piezas', 'Aduana', 'Cómo se cruzó con la ODC', 'Qué hacer', 'Historial de compras'],
     BW + [13, 16, 11, 26, 9, 8, 32, 28, 16, 70], L4, {7: MXN, 8: MXN, 9: MXN}, 15)
hoja(wb, 'Cambio masivo', B + ['Costo HOY en Shopify', 'COSTO NUEVO', 'Diferencia', 'De qué lista sale', 'Qué se hace',
                               'ID de inventario en Shopify'],
     BW + [13, 13, 11, 12, 34, 44], CM, {7: MXN, 8: MXN, 9: MXN}, 11)
hoja(wb, 'Todos los SKU',
     B + ['Costo en Shopify', 'Compras completas', 'Piezas compradas', 'COSTO PROMEDIO', 'Compra más barata', 'Compra más cara',
          'Última orden que llegó', 'Costo de esa orden', 'Diferencia (Shopify − promedio)', 'Diferencia %', 'Lista', 'Detalle',
          'Historial de compras', 'Nota'],
     BW + [13, 10, 10, 14, 12, 12, 17, 12, 13, 10, 34, 40, 90, 22],
     todos, {7: MXN, 10: MXN, 11: MXN, 12: MXN, 14: MXN, 15: MXN, 16: PCT}, 17)
hoja(wb, 'Historial de compras',
     ['Proveedor', 'Producto', 'Variante', 'SKU', 'Orden de compra', 'Fecha de la orden', 'Piezas', 'Costo US por pieza',
      'Costo por pieza MXN (ya con envío, comisión y aduana)', '¿Entra al promedio?', 'Cambio del precio US contra la compra anterior',
      'Cómo se cruzó'],
     [14, 40, 26, 17, 24, 12, 8, 12, 18, 34, 16, 12],
     historial, {6: 'dd/mm/yyyy', 8: USD, 9: MXN, 11: PCT})
hoja(wb, 'Compras sin asignar',
     ['Orden de compra', 'Fecha', 'Producto (como viene en la tabla)', 'Variante', 'SKU que trae la tabla', 'Piezas',
      'Costo US por pieza', 'Costo por pieza MXN', 'Por qué no se pudo asignar', 'SKU de Shopify con ese mismo nombre (para corregir)'],
     [24, 12, 42, 22, 20, 8, 12, 14, 46, 80],
     sin_asig, {2: 'dd/mm/yyyy', 7: USD, 8: MXN})

out = os.path.join(REPO, 'informes', 'COSTO_PROMEDIO_POR_SKU_%d%s%d.xlsx' % (HOY.day, MES[HOY.month - 1], HOY.year))
wb.save(out)
json.dump([{'iid': r['iid'], 'sku': r['k'], 'prod': r['p'], 'var': r['v'], 'activo': r['st'], 'antes': r['cs'],
            'nuevo': r['prop'], 'lista': r['g'], 'estimada': r['est']} for r in _cm],
          open(os.path.join(REPO, '.scratch', 'cambio_masivo.json'), 'w'), ensure_ascii=False, indent=1)
print(out)
print('compras nuevas:', ', '.join(sorted(NUEVAS)))
for g in (1, 2, 3, 4):
    a = [r for r in act if r['g'] == g]
    print('  lista %d: %4d activas (%4d con stock) + %3d no activas' % (g, len(a), sum(1 for r in a if r['q'] > 0),
                                                                     sum(1 for r in F if r['g'] == g and not r['st'])))
a4 = [r for r in act if r['g'] == 4]
print('  lista 4 activas: ya %d | vacio %d | otro costo %d | estimada %d | por nombre %d' % (
    sum(1 for r in a4 if r['ya']), sum(1 for r in a4 if not r['ya'] and r['cs'] is None),
    sum(1 for r in a4 if not r['ya'] and r['cs'] is not None), sum(1 for r in a4 if r['est']),
    sum(1 for r in a4 if any(x[6] for x in r['h']))))
print('  cambio masivo: %d variantes (%d activas) | historial %d | sin asignar %d' % (
    len(_cm), sum(1 for r in _cm if r['st']), len(historial), len(sin_asig)))
