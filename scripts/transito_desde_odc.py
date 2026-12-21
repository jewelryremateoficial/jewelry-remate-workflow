#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reescribe en scripts/transit_base.json las ordenes en camino, renglon por renglon,
segun el COLOR de su ODC en el Drive (Reyna, 24 nov 2026).

  verde          -> ya llego (arrived)
  rojo           -> no llego / cancelado: sale de "en camino" y se anota aparte
  cualquier otro -> sigue en camino

Sin inferencias por stock: el stock solo se usa para AVISAR de diferencias.
Los ODC se leen con scripts/odc_colores.py de .scratch/odc24/<ORDEN>.json.

  python3 scripts/transito_desde_odc.py
"""
import json, os, sys, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import odc_colores as oc

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(REPO, '.scratch', 'odc24')
# orden -> (nombre que ya tenia en la pagina, fecha)
ORD = {
    'ZOEY100926':    ('ZOEY100926 (del Drive, verdes = inventariado al 22 oct)', '2026-09-10'),
    'CYNTHIA180926': ('CYNTHIA180926 (de su ODC del Drive, verdes = ya inventariadas)', '2026-10-22'),
    'HAIFENG121026': ('HAIFENG121026 (de su ODC del Drive)', '2026-10-12'),
    'ZOEY231026':    ('ZOEY231026 (de su ODC del Drive)', '2026-10-23'),
    'NANCY241026':   ('NANCY241026 (de su ODC del Drive)', '2026-10-24'),
    'HAIFENG271026': ('HAIFENG271026 EXPRESS (de su ODC del Drive)', '2026-10-27'),
    'HAIFENG191126': ('HAIFENG191126 (de su ODC del Drive)', '2026-11-19'),
    'CYNTHIA131126': ('CYNTHIA131126 (de su ODC del Drive)', '2026-11-13'),
    'ZOEY021226':    ('ZOEY021226 (de su ODC del Drive)', '2026-12-02'),
    'NANCY041226':   ('NANCY041226 (de su ODC del Drive)', '2026-12-04'),
    'CYNTHIA151226': ('CYNTHIA151226 (de su ODC del Drive)', '2026-12-15'),
}


_f = os.path.join(REPO, 'datos', 'verde_sin_subir.json')
SIN_SUBIR = ({k: {x['sku'] for x in v} for k, v in json.load(open(_f)).items()}
             if os.path.isfile(_f) else {})


# Ordenes que Reyna ya dio por CERRADAS aunque la hoja no este toda en verde
# (datos/ordenes_cerradas.json): todo lo que no esta en rojo ya llego y nada queda en camino.
# 'parciales' = SKU que llegaron con menos piezas de las pedidas.
_c = os.path.join(REPO, 'datos', 'ordenes_cerradas.json')
CERRADAS = json.load(open(_c)) if os.path.isfile(_c) else {}


NOMBRES = {}
for _v in sorted(glob.glob(os.path.join(REPO, '.scratch', 'vp_0*.json'))):
    for _n in json.load(open(_v))['data']['productVariants']['nodes']:
        if _n.get('sku'):
            NOMBRES[_n['sku'].strip()] = (_n['product']['title'],
                                          '' if _n['title'] == 'Default Title' else _n['title'])


def lineas(orden):
    o = oc.leer(os.path.join(DIR, orden + '.json'))
    ok, rojas, fuera = [], [], []
    for l in o['lineas']:
        # sin nombre en la hoja pero con SKU: el nombre sale del catalogo de Shopify
        if not l['prod'] and l['sku'] in NOMBRES:
            l['prod'], v = NOMBRES[l['sku']]
            l['var'] = l['var'] or v
        if not l['sku'] and not l['cu'] and (not l['prod'] or l['qty'] <= 1):
            fuera.append(l); continue            # renglon de totales o sin precio ni nombre
        if l['color'] == 'rojo':
            rojas.append(l); continue
        if l['qty'] <= 0:
            fuera.append(l); continue
        llego = l['color'] == 'verde'
        if orden in CERRADAS:
            ok.append({'title': l['prod'] or 'PRODUCTO NUEVO', 'variant': l['var'], 'sku': l['sku'],
                       'qty': CERRADAS[orden].get('parciales', {}).get(l['sku'], l['qty']), 'arrived': True})
            continue
        # Verde en la hoja pero todavia SIN subir en EasyScan/Shopify: se queda en camino.
        # Si se diera por llegado, esas piezas no estarian ni en stock ni en camino y la
        # orden sugerida las volveria a pedir. La lista sale del cruce contra el stock y
        # contra el registro de EasyScan (datos/verde_sin_subir.json).
        if llego and l['sku'] in SIN_SUBIR.get(orden, ()):
            llego = False
        ok.append({'title': l['prod'] or 'PRODUCTO NUEVO', 'variant': l['var'], 'sku': l['sku'],
                   'qty': l['qty'], 'arrived': llego})
    return ok, rojas, fuera


def main():
    rojas_todas = {}
    nuevas = {}
    for orden, (nombre, fecha) in ORD.items():
        ok, rojas, fuera = lineas(orden)
        nuevas[orden] = {'name': nombre, 'date': fecha, 'base': orden, 'lines': ok}
        rojas_todas[orden] = rojas
        a = [l for l in ok if l['arrived']]; p = [l for l in ok if not l['arrived']]
        print('%-14s llego %3d renglones / %4d pz | en camino %3d / %4d pz | en rojo %2d / %3d pz | fuera %d' % (
            orden, len(a), sum(l['qty'] for l in a), len(p), sum(l['qty'] for l in p),
            len(rojas), sum(l['qty'] for l in rojas), len(fuera)))
    for ruta in (os.path.join(REPO, 'scripts', 'transit_base.json'),
                 os.path.join(REPO, '.scratch', 'transit_base.json')):
        tb = json.load(open(ruta))
        out = []; vistos = set()
        for o in tb:
            base = o.get('base') or (o.get('name') or '').split()[0]
            if base in nuevas:
                out.append(nuevas[base]); vistos.add(base)
            else:
                o['base'] = base; out.append(o)
        for k in ORD:
            if k not in vistos:
                out.append(nuevas[k])
        json.dump(out, open(ruta, 'w'), ensure_ascii=False)
    json.dump(rojas_todas, open(os.path.join(REPO, 'datos', 'no_llegaron.json'), 'w'),
              ensure_ascii=False, indent=1)
    tb = json.load(open(os.path.join(REPO, 'scripts', 'transit_base.json')))
    print()
    t = 0
    for o in tb:
        p = [l for l in o['lines'] if not l.get('arrived')]
        t += sum(l['qty'] for l in p)
        print('  %-14s en camino %4d renglones / %5d pz' % (o['base'], len(p), sum(l['qty'] for l in p)))
    print('  TOTAL EN CAMINO %d pz' % t)


if __name__ == '__main__':
    main()
