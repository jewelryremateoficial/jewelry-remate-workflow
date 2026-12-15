#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lee una ODC bajada del Drive CON sus colores y dice que renglones ya llegaron.

Reyna, 24 nov 2026: "tienes que analizar realmente, en las ordenes, los colores. Si
estan en verdes, es porque ya llegaron."  Verde = inventariado. Rojo = no llego /
cancelado. Blanco o gris = pendiente.

Entrada: el JSON de spreadsheets.get con includeGridData sobre ODC!A1:L<n> y los campos
formattedValue + effectiveFormat.backgroundColor (pesa >200 KB, asi que el conector lo
guarda solo en un archivo). Se usa como modulo:  leer(ruta) -> dict con encabezado,
renglones y totales.
"""
import json, re, sys


def color(c):
    """verde / rojo / amarillo / blanco / gris / otro, de un backgroundColor."""
    if not c:
        return 'blanco'
    r, g, b = c.get('red', 0), c.get('green', 0), c.get('blue', 0)
    if g >= 0.75 and r <= 0.75 and b <= 0.75 and g - max(r, b) >= 0.15:
        return 'verde'
    if r >= 0.8 and g <= 0.45 and b <= 0.45:
        return 'rojo'
    if r >= 0.9 and g >= 0.85 and b <= 0.6:
        return 'amarillo'
    if r >= 0.97 and g >= 0.97 and b >= 0.97:
        return 'blanco'
    if abs(r - g) < 0.04 and abs(g - b) < 0.04:
        return 'gris'
    return 'otro'


def num(x):
    x = (x or '').replace('$', '').replace(',', '').replace('USD', '').strip()
    try:
        return float(x)
    except ValueError:
        return None


def leer(ruta):
    d = json.load(open(ruta))
    hoja = d['content']['sheets'][0]
    filas = hoja['data'][0].get('rowData', [])
    M = []
    for f in filas:
        vals = f.get('values', []) if f else []
        M.append([((v.get('formattedValue') or '').strip(),
                   color((v.get('effectiveFormat') or {}).get('backgroundColor'))) for v in vals])
    # encabezado de la tabla: el renglon que trae PRODUCTO y SKU
    hi = None
    for i, r in enumerate(M):
        t = [x[0].upper() for x in r]
        if ('PRODUCTO' in t or 'PRODUCT' in t) and 'SKU' in t:
            hi = i; break
    if hi is None:
        sys.exit('no encuentro el encabezado PRODUCTO/SKU en ' + ruta)
    H = [x[0].upper().replace('\n', ' ') for x in M[hi]]

    def col(*nombres):
        for n in nombres:
            for j, h in enumerate(H):
                if h == n or h.startswith(n):
                    return j
        return None
    cP, cV, cS = col('PRODUCTO', 'PRODUCT'), col('VARIANTE', 'VARIANT'), col('SKU')
    # CYNTHIA131126 (15 dic 2026): la variante va en la columna siguiente al producto, sin titulo
    if cV is None and cP is not None and cP + 1 < len(H) and H[cP + 1] == '':
        cV = cP + 1
    cQ = col('QTY', 'PEDIR', 'CANT', 'PIEZAS')
    cU = col('PRECIO', 'PRICE', 'COSTO UNIT', 'UNIT PRICE')
    cT = col('SUBTOTAL', 'TOTAL', 'AMOUNT')
    cabeza = {}
    for r in M[:hi]:
        t = [x[0] for x in r]
        for j, x in enumerate(t):
            k = x.upper()
            if k in ('TOTAL ODC', 'SHIPPING', 'DISCOUNT', 'PAGADO', 'PAY') and j + 1 < len(t):
                cabeza.setdefault(k, t[j + 1])
    out = []
    total_hoja = None
    for i in range(hi + 1, len(M)):
        r = M[i]
        g = lambda j: (r[j][0] if j is not None and j < len(r) else '')
        todo = ' '.join(x[0] for x in r).upper()
        if re.search(r'\bTOTAL\b', todo) and not g(cS) and num(g(cQ)) is None or \
           (g(cP).upper() == 'TOTAL') or (g(cU).lower() == 'total'):
            # renglon de cierre: el ultimo monto es el total de la hoja
            ms = [num(x[0]) for x in r if x[0].startswith('$')]
            ms = [m for m in ms if m is not None]
            if ms:
                total_hoja = ms[-1]
            break
        q, u = num(g(cQ)), num(g(cU))
        if q is None and u is None and not g(cP) and not g(cS):
            continue
        cols = [x[1] for x in r[:max(cS or 0, cP or 0) + 1]]
        cP_color = r[cP][1] if cP is not None and cP < len(r) else 'blanco'
        # el color del renglon lo manda la celda del PRODUCTO; si esa no dice nada,
        # la mayoria de las celdas de la izquierda (foto, variante, sku)
        est = cP_color
        if est not in ('verde', 'rojo'):
            for c in ('verde', 'rojo'):
                if cols.count(c) >= 2:
                    est = c
        out.append({'fila': i + 1, 'prod': g(cP), 'var': g(cV), 'sku': g(cS).split('\n')[0].strip(),
                    'qty': int(q) if q is not None else 0, 'cu': u if u is not None else 0.0,
                    'tot': num(g(cT)), 'color': est})
    return {'cabeza': cabeza, 'lineas': out, 'total_hoja': total_hoja,
            'cols': {'prod': cP, 'var': cV, 'sku': cS, 'qty': cQ, 'cu': cU, 'tot': cT}}


if __name__ == '__main__':
    import collections
    for ruta in sys.argv[1:]:
        o = leer(ruta)
        L = o['lineas']
        c = collections.Counter(l['color'] for l in L)
        pz = collections.Counter()
        for l in L:
            pz[l['color']] += l['qty']
        suma = sum(l['qty'] * l['cu'] for l in L)
        print('%s' % ruta.rsplit('/', 1)[-1])
        print('   encabezado:', o['cabeza'])
        print('   renglones %d | piezas %d | suma %.2f | total de la hoja %s' % (
            len(L), sum(l['qty'] for l in L), suma, o['total_hoja']))
        print('   por color (renglones):', dict(c))
        print('   por color (piezas):   ', dict(pz))
