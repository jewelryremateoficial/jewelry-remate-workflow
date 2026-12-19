#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reescribe datos/precios/informe_2026.json desde el INFORME DE INVERSION 2026 del Drive.

Antes ese archivo se llenaba a mano y se quedaba viejo: el 24 nov 2026 llevaba 15 dias
sin tocarse y le faltaban guias de cinco ordenes (Reyna: "ya se ha pagado mas mercancia
y se ha pagado Shop and Cross tambien").

Como se usa (mismo .txt que pide dump_inversion_mes.py):
  1. get_file_metadata del archivo 11prWt5jLEhzro3hS1xD9-erN3I5LC9KEJl_cTpi8hU0 con
     snippetVerbosity MAX_ALLOWED; guardar el contentSnippet en .scratch/informe.txt
  2. python3 scripts/dump_informe.py            (compara y reescribe)
  3. python3 scripts/dump_inversion_mes.py .scratch/informe.txt
  4. python3 scripts/build_precios.py

sc       = suma de TOTAL INV X ORDEN de la hoja SHOP AND CROSS 2026. Esa columna es
           16% + dimension extra + mercancia especial + envio nacional (a veces el 16%
           se cobra en otro folio y no entra). Se localiza como el monto que cuadra con
           la suma de los 2 a 4 montos que lo preceden; la columna TOTAL de cierre de
           folio nunca cuadra asi, por eso no se confunde.
sc_cajas = guias DISTINTAS con pago. Dos renglones con la misma guia son una caja.
inv      = lo realmente pagado, de INVERSION PROVEEDORES: por enlace los 6 primeros
           montos son INV USD, INV MXN, 3% USD, 3% MXN, TOTAL USD, TOTAL MXN.

Cada renglon se valida; lo que no cuadra se imprime y NO se suma. Antes de escribir
se compara contra lo guardado: las ordenes viejas deben salir identicas.
"""
import re, sys, json, os, collections

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRADA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, '.scratch', 'informe.txt')
SALIDA = os.path.join(REPO, 'datos', 'precios', 'informe_2026.json')
MESES = 'enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre'
MES = re.compile(r'^(%s)\s*(\d{4}),' % MESES)
NM = {m: i + 1 for i, m in enumerate(MESES.split('|'))}
# como se capturan en las hojas -> como se llaman en la tabla de precios
REN = {'RITA': 'RITA300926', 'HAIFENG120827': 'HAIFENG120826',
       'HAIFENG MAYOREO': 'HAIFENG290926 MAYOREO', 'HAIFENG271026 EXPRESS': 'HAIFENG271026',
       # 26 nov 2026: pagos capturados solo como "CYNTHIA" (2,000 USD PayPal + 1,000 USD Flylink);
       # son de la CYNTHIA131126 (Reyna lo confirmo el 1 dic 2026; aun no le pone la clave completa en el informe).
       'CYNTHIA': 'CYNTHIA131126',
       # 15 dic 2026: la guia 84727020421 esta capturada sin orden; su valor ($5,924.53) es
       # exactamente el enlace HAIFENG191126-2.
       '84727020421': 'HAIFENG191126'}
MEDIOS = {'FLYLINK', 'PAYPAL', 'ALIBABA', 'WISE', 'TRANSFERENCIA'}


def hoja(s, n):
    m = re.search(r'^# ' + re.escape(n) + r'\n\n```(.*?)```', s, re.S | re.M)
    if not m:
        sys.exit('no encuentro la hoja %r en %s' % (n, ENTRADA))
    return m.group(1)


def shop_and_cross(s):
    # tambien un entero suelto entre comas ("1030"): a veces capturan el envio nacional sin formato
    MON = re.compile(r'\$?\d{1,3}(?:,\d{3})*\.\d{2}|(?<=,)\d{2,5}(?=,)')
    num = lambda x: float(x.replace('$', '').replace(',', ''))
    tot = collections.defaultdict(float); guias = collections.defaultdict(set); malas = []
    for ln in hoja(s, 'SHOP AND CROSS 2026').split('\n'):
        if not MES.match(ln):
            continue
        f = ln.split(','); orden = f[1].strip()
        if not orden:
            continue
        orden = REN.get(orden, orden)
        T = [num(x) for x in MON.findall(ln)]
        ti = None
        for i in range(len(T) - 1, 1, -1):
            for r in (4, 3, 2):
                if i - r >= 0 and abs(sum(T[i - r:i]) - T[i]) < 0.02:
                    ti = T[i]; break
            if ti is not None:
                break
        if ti is None:
            malas.append(ln[:140]); continue
        tot[orden] += ti
        for i, x in enumerate(f):
            if x.strip().startswith('$') or MON.fullmatch(x.strip()):
                if f[i - 1].strip():
                    guias[orden].add(f[i - 1].strip())
                break
    return ({k: round(v, 4) for k, v in tot.items()}, {k: len(v) for k, v in guias.items()}, malas)


def pagado(s):
    MONTO = re.compile(r'\$\d{1,3}(?:,\d{3})*[.,]\d{2}|\d{1,3}(?:,\d{3})*\.\d{2}USD')

    def num(x):
        x = x.replace('$', '').replace('USD', '')
        if re.search(r',\d{2}$', x) and '.' not in x:
            x = x[::-1].replace(',', '.', 1)[::-1]
        return float(x.replace(',', ''))
    acc = collections.defaultdict(lambda: {'usd': 0.0, 'mxn': 0.0, 'pagos': 0, 'm': set()})
    malas = []; sinpagar = set(); ultima = None
    for ln in hoja(s, 'INVERSION PROVEEDORES').split('\n'):
        m = MES.match(ln)
        if not m:
            continue
        orden = ln.split(',')[1].strip()
        if not orden:
            continue
        # renglon de pago con la celda de ORDEN vacia (celdas combinadas): la primera columna que
        # queda es el medio de pago; pertenece a la orden del renglon de arriba
        if orden in MEDIOS and ultima:
            orden = ultima
        orden = REN.get(orden, orden)
        ultima = orden
        T = MONTO.findall(ln)
        # 19 dic 2026: pago directo capturado sin la celda del 3% en pesos (CYNTHIA131126-4,
        # 774 USD por Flylink): quedan 5 montos -> INV USD, INV MXN, 3% USD en cero, TOTAL USD,
        # TOTAL MXN. Solo se acepta si el total repite la inversion; se le repone el cero.
        if len(T) == 5:
            w = [num(x) for x in T]
            if (T[0].endswith('USD') and T[1].startswith('$') and T[2].endswith('USD')
                    and T[3].endswith('USD') and T[4].startswith('$') and w[0] > 0 and w[2] == 0
                    and abs(w[0] - w[3]) < 0.005 and abs(w[1] - w[4]) < 0.005):
                T = T[:3] + ['$0.00'] + T[3:]
        if len(T) < 6:
            sinpagar.add(orden); continue
        v = [num(x) for x in T[:6]]
        ok = abs(v[1] + v[3] - v[5]) <= 0.5 or abs(v[0] + v[2] - v[4]) <= 0.5
        # pago directo, sin comision: la hoja deja el 3% y el TOTAL USD en cero
        if v[2] == 0 and v[4] == 0 and v[0] > 0:
            ok = True
        if not ok:
            malas.append(ln[:90]); continue
        a = acc[orden]
        a['usd'] += v[4] if v[4] > 0 else v[0] + v[2]
        a['mxn'] += v[5]; a['pagos'] += 1; a['m'].add((int(m.group(2)), NM[m.group(1)]))
    out = {}
    for k, a in acc.items():
        y, mn = max(a['m'])
        out[k] = {'usd': round(a['usd'], 2), 'mxn': round(a['mxn'], 2), 'pagos': a['pagos'],
                  'mes': '%04d-%02d' % (y, mn)}
    return out, malas, sorted(sinpagar)


def main():
    s = open(ENTRADA).read()
    sc, cajas, m1 = shop_and_cross(s)
    inv, m2, sinpagar = pagado(s)
    for t, mm in (('SHOP AND CROSS', m1), ('INVERSION PROVEEDORES', m2)):
        print('%s: %d renglones sin cuadrar' % (t, len(mm)))
        for x in mm:
            print('    NO CUADRA:', x)
    viejo = json.load(open(SALIDA)) if os.path.isfile(SALIDA) else {'sc': {}, 'sc_cajas': {}, 'inv': {}}
    print('\nShop and Cross que cambia:')
    for k in sorted(set(sc) | set(viejo['sc'])):
        a, n = viejo['sc'].get(k), sc.get(k)
        if a is None or n is None or abs(a - n) >= 0.05 or viejo['sc_cajas'].get(k) != cajas.get(k):
            print('  %-24s %12s -> %12s   cajas %s -> %s' % (
                k, '—' if a is None else '%.2f' % a, '—' if n is None else '%.2f' % n,
                viejo['sc_cajas'].get(k, '—'), cajas.get(k, '—')))
    print('\nPagado que cambia:')
    for k in sorted(set(inv) | set(viejo['inv'])):
        a, n = viejo['inv'].get(k), inv.get(k)
        if not a or not n or abs(a['mxn'] - n['mxn']) >= 0.05 or a['pagos'] != n['pagos']:
            print('  %-24s %14s -> %14s MXN   pagos %s -> %s' % (
                k, '—' if not a else '%.2f' % a['mxn'], '—' if not n else '%.2f' % n['mxn'],
                a['pagos'] if a else '—', n['pagos'] if n else '—'))
    if sinpagar:
        print('\ncon enlaces capturados aun sin pagar:', ', '.join(sinpagar))
    if m1 or m2:
        sys.exit('\nhay renglones sin cuadrar: NO se escribio nada. Revisalos primero.')
    json.dump({'sc': sc, 'sc_cajas': cajas, 'inv': inv}, open(SALIDA, 'w'), ensure_ascii=False, indent=1)
    print('\nescrito', os.path.relpath(SALIDA, REPO))


if __name__ == '__main__':
    main()
