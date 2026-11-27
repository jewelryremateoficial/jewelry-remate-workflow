#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""costos.html — costo unitario por articulo en pesos, con su historial de compras.

Reyna, 24 nov 2026: "ver el costo unitario por articulo en pesos mexicanos y ver que
productos si lo tienen y que productos no lo tienen, el actualizado. En base al
actualizado, ver el historial de compras anteriores de cada SKU y promediarlo."

De donde sale cada numero
  - El costo de cada compra es el MISMO de la tabla de precios: se lee el bloque ORD ya
    publicado en precios.html y se aplica la misma formula
        (producto + su parte del envio + comision Alibaba) x TC + su parte de la aduana
    por pieza. Los relojes CON CAJA llevan sus 10 USD, igual que alla.
  - El promedio es PONDERADO POR PIEZAS y solo cuenta ordenes que ya llegaron completas
    (las que no tienen renglones pendientes en scripts/transit_base.json). Una orden en
    camino trae la aduana estimada: se ensena en el historial, marcada, pero no promedia.
  - El costo que tiene Shopify hoy es inventoryItem.unitCost, bajado a
    .scratch/costos_shopify.json.

Se corre DESPUES de build_precios.py:   python3 scripts/build_costos.py
"""
import json, re, os, datetime, collections, unicodedata, html as H

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOY = (datetime.date.fromisoformat(os.environ['OC_HOY'])
       if os.environ.get('OC_HOY') else datetime.date.today())
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
         'septiembre', 'octubre', 'noviembre', 'diciembre']
CAJA_USD = 10.0
TOL_PCT, TOL_MXN = 0.03, 2.0      # dentro de 3% o de 2 pesos se da por bueno
VAR_USD = 0.15                    # 15% entre la compra mas barata y la mas cara = "cambio de precio"

pre = open(os.path.join(REPO, 'precios.html'), encoding='utf-8').read()
ORD = json.loads(re.search(r'var ORD=(\{.*?\});', pre, re.S).group(1))
TB = json.load(open(os.path.join(REPO, 'scripts', 'transit_base.json')))
EN_CAMINO = {(o.get('base') or o['name'].split()[0]) for o in TB
             if any(not l.get('arrived') for l in o['lines'])}
SHOP = json.load(open(os.path.join(REPO, '.scratch', 'costos_shopify.json')))
# Reyna, 27 nov 2026: "cada producto que entra tienes que promediar el costo por articulo".
# Ya NO se espera a que la orden llegue completa: un renglon que ya llego (verde en la ODC y
# subido a Shopify = 'arrived' en transit_base.json) entra al promedio desde ese momento, con
# la aduana estimada de su orden mientras no se termine de pagar el Shop and Cross.
def _nn(t):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFD', (t or '').upper())
                  .encode('ascii', 'ignore').decode()).strip()


LLEGO_SKU, LLEGO_NOM = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for _o in TB:
    _b = _o.get('base') or _o['name'].split()[0]
    for _l in _o['lines']:
        if _l.get('arrived'):
            if _l.get('sku'):
                LLEGO_SKU[_b][(_l['sku'], _l['qty'])] += 1
            else:
                LLEGO_NOM[_b][(_nn(_l.get('title')), _nn(_l.get('variant')), _l['qty'])] += 1


def ya_llego(k, l):
    """El renglon l de la orden en camino k ya llego? (consume la marca para no contarla dos veces)"""
    s = (l.get('sku') or '').strip()
    c, key = ((LLEGO_SKU[k], (s, l['cant'])) if s else
              (LLEGO_NOM[k], (_nn(l.get('prod')), _nn(l.get('var')), l['cant'])))
    if c[key] > 0:
        c[key] -= 1
        return True
    return False


# Renglones en ROJO de la ODC (no llegaron): se ven en el historial, pero no promedian.
_nl = os.path.join(REPO, 'datos', 'no_llegaron.json')
NO_LLEGO = ({k: {(x.get('sku') or '', x.get('qty')) for x in v} for k, v in json.load(open(_nl)).items()}
            if os.path.isfile(_nl) else {})

PREF = [('HAIFENG', 'HAIFENG'), ('ZOEY', 'ZOEY'), ('CYNTHIA', 'CYNTHIA CAO'), ('NANCY', 'NANCY VIP'),
        ('DINADU', 'DINA DU'), ('COCOMA', 'COCOMA'), ('MOLLY', 'MOLLY'), ('DONGAI', 'DONGAI'),
        ('RITA', 'RITA')]


def prov(k):
    for a, b in PREF:
        if k.startswith(a):
            return b
    return ''


def fecha(k):
    m = re.search(r'(\d{2})(\d{2})(\d{2})', k)
    if not m:
        return '2000-01-01'
    d, mo, y = m.groups()
    try:
        return datetime.date(2000 + int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return '2000-01-01'


def con_caja(l):
    t = ((l.get('var') or '') + ' ' + (l.get('prod') or '')).upper()
    return 'SIN CAJA' not in t and 'CON CAJA' in t and 'RELOJ' in t


def costo_por_pieza(o):
    """La formula de la tabla de precios; devuelve [(linea, costo unitario MXN)]."""
    costo, ship, sc, tc = o['costo'], o['shipping'], o['sc'], o.get('tc', 20.0)
    ps = ship / costo if costo else 0
    pa = o.get('alibaba', 0.03)
    filas = []
    for l in o['lineas']:
        cu = l['cu'] + (CAJA_USD if con_caja(l) else 0)
        F = cu * l['cant']
        filas.append((l, F * (1 + ps) * (1 + pa)))
    tot = sum(i for _, i in filas) or 1
    return [(l, (i * tc + sc * i / tot) / l['cant']) for l, i in filas if l['cant']]


# ---- historial por SKU ----
hist = collections.defaultdict(list)
sin_asignar = []          # compras que no se pueden colgar de ningun SKU de Shopify (van al listado)
for k, o in ORD.items():
    completa = k not in EN_CAMINO
    for l, m in costo_por_pieza(o):
        s = (l.get('sku') or '').strip()
        llego = completa or ya_llego(k, l)
        est = 0 if completa else 1                      # aduana estimada (la orden no ha cerrado)
        if not s:
            sin_asignar.append({'o': k, 'f': fecha(k), 'p': l.get('prod') or '', 'v': l.get('var') or '', 'k': '',
                                'q': l['cant'], 'usd': l['cu'], 'm': round(m, 2), 'ok': 1 if llego else 0, 'est': est,
                                'por': 'el renglon no trae SKU en la tabla de precios'})
            continue
        ok = 2 if (s, l['cant']) in NO_LLEGO.get(k, ()) else (1 if llego else 0)
        hist[s].append({'o': k, 'f': fecha(k), 'q': l['cant'], 'm': round(m, 2),
                        'usd': l['cu'], 'ok': ok, 'est': est})

# ---- productos nuevos que la ODC trae SIN SKU pero ya estan dados de alta en Shopify ----
# (Reyna, 26 nov 2026: "a los nuevos productos de las nuevas compras que ya estan dados de alta
# en Shopify, ponerles el costo tambien".)  Se cuelgan por NOMBRE solo cuando no hay duda: el
# nombre del renglon es identico al de un producto de Shopify y ese producto tiene una sola
# variante (o una variante que se llama igual que la del renglon). Quedan marcados 'nom'.
def _n(t):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFD', (t or '').upper())
                  .encode('ascii', 'ignore').decode()).strip()


_por_nombre = collections.defaultdict(list)
for v in SHOP:
    if v['sku']:
        _por_nombre[_n(v['prod'])].append(v)
_resto = []
for x in sin_asignar:
    nm = _n(x['p'])
    c = _por_nombre.get(nm, []) if (nm and not nm.startswith('PRODUCTO NUEVO')) else []
    if len(c) > 1:
        c2 = [v for v in c if _n(v['var']) == _n(x['v'])]
        c = c2 if len(c2) == 1 else []
    if len(c) == 1 and x['m'] > 0 and not any(h['o'] == x['o'] for h in hist.get(c[0]['sku'], [])):
        hist[c[0]['sku']].append({'o': x['o'], 'f': x['f'], 'q': x['q'], 'm': x['m'], 'usd': x['usd'],
                                  'ok': x['ok'], 'nom': 1, 'est': x.get('est', 0)})
    else:
        _resto.append(x)
print('renglones sin SKU colgados por nombre: %d (quedan sin asignar %d)' % (len(sin_asignar) - len(_resto), len(_resto)))
sin_asignar = _resto

for s in hist:
    hist[s].sort(key=lambda x: x['f'])
_en_shopify = {v['sku'] for v in SHOP if v['sku']}
for k, o in ORD.items():
    for l, m in costo_por_pieza(o):
        s = (l.get('sku') or '').strip()
        if s and s not in _en_shopify:
            sin_asignar.append({'o': k, 'f': fecha(k), 'p': l.get('prod') or '', 'v': l.get('var') or '', 'k': s,
                                'q': l['cant'], 'usd': l['cu'], 'm': round(m, 2), 'ok': 0 if k in EN_CAMINO else 1,
                                'por': 'ese SKU ya no existe en Shopify'})

# ---- una fila por variante de Shopify ----
filas = []
for v in SHOP:
    s = v['sku']
    h = hist.get(s, []) if s else []
    comp = [x for x in h if x['ok'] == 1 and x['m'] > 0]     # un renglon a $0 (regalo, muestra) no promedia
    prom = (sum(x['m'] * x['q'] for x in comp) / sum(x['q'] for x in comp)) if comp else None
    ult = comp[-1] if comp else None
    # Sin compra completa pero con compra en una orden que sigue en camino: se propone el costo
    # de esa compra (trae la aduana estimada) para no dejar el producto nuevo sin costo.
    cam = [x for x in h if x['ok'] == 0 and x['m'] > 0]
    pest = (sum(x['m'] * x['q'] for x in cam) / sum(x['q'] for x in cam)) if (cam and not comp) else None
    cs = v['costo'] if v['costo'] else None
    if not cs:
        est = 'sin' if comp else ('sinest' if h else 'sinnada')
    elif not comp:
        est = 'camino' if h else 'sinhist'
    else:
        dif = cs - prom
        est = 'ok' if (abs(dif) <= TOL_MXN or abs(dif) / prom <= TOL_PCT) else 'mal'
    # Cambio el precio de compra? Se compara el costo en dolares de cada orden (todas, tambien
    # las que vienen en camino): si entre la mas barata y la mas cara hay 15% o mas, se avisa.
    us = [x['usd'] for x in h if x['usd'] > 0]
    dv = 1 if (len(us) >= 2 and max(us) / min(us) >= 1 + VAR_USD) else 0
    filas.append({'dv': dv, 'k': s, 'p': v['prod'], 'v': '' if v['var'] == 'Default Title' else v['var'],
                  'pr': (v['vendor'] or '').strip().upper().replace('M0LLY', 'MOLLY'),
                  'st': 1 if v['status'] == 'ACTIVE' else 0, 'q': v['inv'] or 0,
                  'cs': cs, 'pm': round(prom, 2) if prom else None, 'pe': round(pest, 2) if pest else None,
                  'ul': [ult['o'], ult['m']] if ult else None, 'n': len(comp),
                  'e': est, 'h': [[x['o'], x['f'], x['q'], x['m'], x['usd'], x['ok'], x.get('nom', 0), x.get('est', 0)] for x in h]})

cnt = collections.Counter(f['e'] for f in filas if f['st'])
act = sum(1 for f in filas if f['st'])
print('variantes %d (activas %d)' % (len(filas), act))
for e, t in [('ok', 'con costo al dia'), ('mal', 'con costo desactualizado'),
             ('sin', 'SIN costo, hay historial'), ('sinest', 'SIN costo, solo viene en una orden en camino'),
             ('sinnada', 'SIN costo y sin historial'), ('sinhist', 'con costo, sin historial para comparar'),
             ('camino', 'con costo, solo en orden en camino')]:
    print('   %-46s %5d' % (t, cnt.get(e, 0)))

# comprobacion contra la tabla de precios: el primer renglon de CYNTHIA070126 sale 313.73
_c = costo_por_pieza(ORD['CYNTHIA070126'])[0][1]
print('comprobacion formula (CYNTHIA070126 renglon 1, debe dar 313.73): %.2f' % _c)
assert abs(_c - 313.73) < 0.01

CORTE = '%d de %s de %d' % (HOY.day, MESES[HOY.month - 1], HOY.year)
PROVS = sorted({f['pr'] for f in filas if f['pr']})

PAGE = r'''<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Costo por artículo · Jewelry Remate MX</title>
<style>
:root{--bg:#f6f7fb;--card:#fff;--ink:#15192b;--muted:#6b7285;--line:#e4e7f0;--a:#c0392b;--a-bg:#fdecea;
--ok:#1e7d46;--ok-bg:#e8f5ee;--warn:#b26a00;--warn-bg:#fdf3e0;--blue:#20508c;--blue-bg:#e8effa;--gray-bg:#f0f1f5}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.nav{background:#0d1226;padding:0 18px}.navin{max-width:1600px;margin:0 auto;display:flex;gap:4px;flex-wrap:wrap}
.nl{display:block;padding:9px 14px;font-size:13px;font-weight:600;text-decoration:none;color:#9aa3c0;border-bottom:2px solid transparent}
.nl:hover{color:#fff}.nl.on{color:#fff;border-bottom-color:#e8b93c}
.top{background:#141a33;color:#fff;padding:0 18px}
.in{max-width:1600px;margin:0 auto;display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.brand{padding:12px 0;font-weight:700}.brand small{display:block;font-weight:400;font-size:11px;color:#9aa3c0}
.actz{margin-left:auto;background:#1f6f4a;border:1px solid #39b07a;border-radius:9px;padding:5px 13px;font-size:11px;line-height:1.3;color:#d8f3e6;text-align:right}
.actz b{color:#fff;font-size:13px;font-weight:800}
.wrap{max-width:1600px;margin:0 auto;padding:18px}
.intro{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 18px;margin-bottom:14px;max-width:1100px}
.intro p{margin:0 0 6px}.intro p:last-child{margin:0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:14px}
.cd{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;cursor:pointer;text-align:left;font:inherit;color:inherit}
.cd:hover{border-color:#b9c0d6}.cd.on{outline:2px solid #141a33}
.cd span{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
.cd b{font-size:24px;font-variant-numeric:tabular-nums}.cd i{display:block;font-style:normal;font-size:12px;color:var(--muted)}
.cd.r b{color:var(--a)}.cd.w b{color:var(--warn)}.cd.g b{color:var(--ok)}
.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.bar input[type=search],.bar select{font:inherit;padding:8px 11px;border:1px solid var(--line);border-radius:9px;background:#fff;color:inherit}
.bar input[type=search]{flex:1;min-width:230px;max-width:420px}
.bar label{font-size:13px;color:var(--muted);display:flex;gap:6px;align-items:center}
.btn{font:inherit;font-weight:600;padding:8px 14px;border-radius:9px;border:1px solid #141a33;background:#141a33;color:#fff;cursor:pointer}
.btn.sec{background:#fff;color:#141a33}.btn:disabled{opacity:.45;cursor:default}
.cnt{font-size:13px;color:var(--muted);margin-left:auto}
.tw{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th{position:sticky;top:0;background:#141a33;color:#fff;text-align:left;padding:9px 10px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;z-index:2}
td{padding:8px 10px;border-top:1px solid var(--line);vertical-align:top}
tr.f{cursor:pointer}tr.f:hover td{background:#fafbfe}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.sk{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.vs{display:block;color:var(--muted);font-size:12px}
.chip{display:inline-block;padding:2px 9px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap}
.c-ok{background:var(--ok-bg);color:var(--ok)}.c-mal{background:var(--warn-bg);color:var(--warn)}
.c-sin{background:var(--a-bg);color:var(--a)}.c-gr{background:var(--gray-bg);color:var(--muted)}.c-bl{background:var(--blue-bg);color:var(--blue)}
.up{color:var(--a);font-weight:700}.dn{color:var(--ok);font-weight:700}
td input.nv{width:86px;font:inherit;text-align:right;padding:5px 7px;border:1px solid var(--line);border-radius:7px;font-variant-numeric:tabular-nums}
td input.nv.ed{border-color:#e8b93c;background:#fffbea}
tr.d td{background:#fafbfe;padding:10px 14px 14px 40px}
.ht{border-collapse:collapse;font-size:12.5px;min-width:560px}
.ht th{position:static;background:none;color:var(--muted);padding:4px 12px 4px 0;border-bottom:1px solid var(--line)}
.ht td{border:0;padding:4px 12px 4px 0}.ht tr.cam td{color:var(--muted);font-style:italic}
.mas{display:block;margin:12px auto;}.foot{color:var(--muted);font-size:12px;margin:16px 2px}
.muted{color:var(--muted)}
</style></head><body>
<div class="nav"><div class="navin"><a class="nl" href="ordenes.html">🚦 Órdenes de compra</a>
<a class="nl" href="precios.html">💲 Tablas de precios</a><a class="nl on" href="costos.html">🧾 Costo por artículo</a></div></div>
<div class="top"><div class="in"><div class="brand">Jewelry Remate MX <small>Costo unitario por artículo, en pesos</small></div>
<div class="actz">Actualizado al <b>__CORTE__</b></div></div></div>
<div class="wrap">
<div class="intro">
<p><b>Qué es esto:</b> cada variante de la tienda con el <b>costo por artículo que tiene capturado en Shopify</b>, junto a lo que de verdad costó según tus órdenes de compra.</p>
<p><b>Cómo se saca el costo de cada compra:</b> es el mismo de la tabla de precios — producto + su parte del envío + comisión de Alibaba, a tipo de cambio 20, más su parte del Shop and Cross — por pieza.</p>
<p><b>El promedio</b> es de todas las compras de ese SKU que <b>ya llegaron</b>, <b>pesado por piezas</b>. En cuanto un producto entra (verde en la ODC y subido a Shopify) ya promedia, aunque su orden no haya llegado completa; mientras la orden no cierre, ese renglón lleva la aduana estimada. Lo que sigue en camino se ve en el historial, en gris, y no promedia; tampoco un renglón marcado en rojo en la ODC (no llegó). A un producto nuevo que solo viene en camino se le propone el costo de esa compra. Toca cualquier renglón para ver su historial.</p>
<p><b>Historial de precios:</b> al abrir un renglón se ve cada compra de ese SKU con su costo en dólares; la flecha dice cuánto subió o bajó contra la compra anterior. La tarjeta <b>El precio de compra cambió</b> junta los que se movieron 15% o más entre órdenes, para revisar si fue aumento del proveedor o un error en la ODC.</p>
<p><b>Costo nuevo:</b> viene sugerido con el promedio. Puedes cambiarlo aquí mismo; se guarda en este navegador. Con <b>Descargar mis cambios</b> sale la lista para aplicarla en Shopify.</p>
</div>
<div class="cards" id="cards"></div>
<div class="bar">
<input type="search" id="q" placeholder="Buscar por nombre, variante o SKU">
<select id="pv"><option value="">Todos los proveedores</option>__PROVS__</select>
<label><input type="checkbox" id="ina"> incluir no activos</label>
<label><input type="checkbox" id="cst"> solo con stock</label>
<button class="btn" id="dl">Descargar mis cambios</button>
<button class="btn sec" id="dla">Descargar lo que se ve</button>
<span class="cnt" id="cnt"></span>
</div>
<div class="tw"><table><thead><tr><th>Producto</th><th>Proveedor</th><th class="n">Stock</th>
<th class="n">Costo en Shopify</th><th class="n">Compras</th><th>Último lote que llegó</th>
<th class="n">Promedio</th><th class="n">Diferencia</th><th>Estado</th><th class="n">Costo nuevo</th></tr></thead>
<tbody id="tb"></tbody></table></div>
<button class="btn sec mas" id="mas">Ver más</button>
<div class="foot">Jewelry Remate MX · costos de __NORD__ órdenes de compra · __NCOMP__ ya completas · generado con scripts/build_costos.py</div>
</div>
<script>
var D=__DATA__;
var EST={ok:['Al día','c-ok'],mal:['Desactualizado','c-mal'],sin:['Sin costo','c-sin'],
sinest:['Sin costo · orden en camino','c-sin'],sinnada:['Sin costo · sin historial','c-sin'],
sinhist:['Sin historial','c-gr'],camino:['Solo en camino','c-bl']};
var GR=[['todos','Todas las variantes','',function(r){return true}],
['sin','Sin costo en Shopify','r',function(r){return r.e==='sin'||r.e==='sinest'||r.e==='sinnada'}],
['mal','Costo desactualizado','w',function(r){return r.e==='mal'}],
['ok','Costo al día','g',function(r){return r.e==='ok'}],
['nh','Sin historial para comparar','',function(r){return r.e==='sinhist'||r.e==='camino'}],
['dv','El precio de compra cambió entre órdenes','w',function(r){return r.dv}]];
var KEY='jr-costos-v1',ed={};try{ed=JSON.parse(localStorage.getItem(KEY)||'{}')||{}}catch(e){}
function save(){try{localStorage.setItem(KEY,JSON.stringify(ed))}catch(e){}}
var st={g:'todos',lim:150,open:{}};
function $(i){return document.getElementById(i)}
function mx(n){return n==null?'—':'$'+n.toLocaleString('es-MX',{minimumFractionDigits:2,maximumFractionDigits:2})}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function norm(s){return String(s||'').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'')}
function base(){var ina=$('ina').checked,cs=$('cst').checked,pv=$('pv').value,q=norm($('q').value.trim());
 return D.filter(function(r){if(!ina&&!r.st)return false;if(cs&&r.q<=0)return false;if(pv&&r.pr!==pv)return false;
  if(q&&norm(r.p+' '+r.v+' '+r.k).indexOf(q)<0)return false;return true})}
function sug(r){return r.pm!=null?r.pm:(r.pe!=null?r.pe:null)}
function nuevo(r){return (r.k&&ed[r.k]!=null)?ed[r.k]:sug(r)}
function cards(B){$('cards').innerHTML=GR.map(function(g){var n=B.filter(g[3]).length;
 return '<button class="cd '+g[2]+(st.g===g[0]?' on':'')+'" data-g="'+g[0]+'"><span>'+g[1]+'</span><b>'+n.toLocaleString('es-MX')+'</b></button>'}).join('')}
function fila(r,i){var e=EST[r.e],dif=(r.cs!=null&&r.pm!=null)?r.cs-r.pm:null,nv=nuevo(r),isEd=r.k&&ed[r.k]!=null;
 var h='<tr class="f" data-i="'+i+'"><td><b>'+esc(r.p)+'</b><span class="vs">'+esc(r.v)+'</span><span class="sk">'+(esc(r.k)||'sin SKU')+(r.st?'':' · no activo')+'</span></td>'+
 '<td>'+esc(r.pr)+'</td><td class="n">'+r.q+'</td><td class="n">'+(r.cs!=null?mx(r.cs):'<span class="chip c-sin">vacío</span>')+'</td>'+
 '<td class="n">'+(r.n||'—')+'</td><td>'+(r.ul?esc(r.ul[0])+'<span class="vs">'+mx(r.ul[1])+'</span>':'<span class="muted">—</span>')+'</td>'+
 '<td class="n"><b>'+mx(r.pm)+'</b></td><td class="n">'+(dif==null?'—':'<span class="'+(dif<0?'up':'dn')+'">'+(dif>0?'+':'')+mx(dif).replace('$-','-$')+'</span>')+'</td>'+
 '<td><span class="chip '+e[1]+'">'+e[0]+'</span></td>'+
 '<td class="n">'+(r.k?'<input class="nv'+(isEd?' ed':'')+'" inputmode="decimal" data-k="'+esc(r.k)+'" value="'+(nv!=null?nv.toFixed(2):'')+'" placeholder="—">':'')+'</td></tr>';
 if(st.open[i]){h+='<tr class="d"><td colspan="10">'+(r.h.length?'<table class="ht"><tr><th>Orden de compra</th><th>Fecha</th><th class="n">Piezas</th><th class="n">Costo US</th><th class="n">Costo por pieza MXN</th><th></th></tr>'+
  r.h.map(function(x,j){var a=j?r.h[j-1][4]:0,d=(a>0&&x[4]>0)?(x[4]/a-1):0,fl=Math.abs(d)>=0.005?' <span class="'+(d>0?'up':'dn')+'">'+(d>0?'▲ +':'▼ ')+(d*100).toFixed(0)+'%</span>':'';
   return '<tr'+(x[5]===1?'':' class="cam"')+'><td>'+esc(x[0])+'</td><td>'+x[1].split('-').reverse().join('/')+'</td><td class="n">'+x[2]+'</td><td class="n">$'+x[4].toFixed(2)+fl+'</td><td class="n">'+mx(x[3])+'</td><td>'+(x[5]===1?(x[7]?'ya llegó · aduana estimada':''):x[5]===2?'no llegó (en rojo en la ODC), no promedia':'en camino · aduana estimada, no promedia')+(x[6]?' · la ODC no trae SKU: cruzada por nombre':'')+'</td></tr>'}).join('')+
  (r.pm==null&&r.pe!=null?'<tr><td colspan="4"><b>Costo de su compra en camino</b> (aduana estimada; se propone mientras llega)</td><td class="n"><b>'+mx(r.pe)+'</b></td><td></td></tr>':'')+
  (r.pm!=null?'<tr><td colspan="4"><b>Promedio pesado por piezas</b> ('+r.n+' compra'+(r.n===1?'':'s')+' que ya llegó'+(r.n===1?'':' / llegaron')+')</td><td class="n"><b>'+mx(r.pm)+'</b></td><td></td></tr>':'')+'</table>'
  :'<span class="muted">Este SKU no aparece en ninguna orden de compra de la tabla de precios, así que no hay de dónde sacarle costo.</span>')+'</td></tr>'}
 return h}
var VIS=[];
function pinta(){var B=base();cards(B);var g=GR.filter(function(x){return x[0]===st.g})[0];VIS=B.filter(g[3]);
 var o={sin:0,sinest:1,sinnada:2,mal:3,camino:4,sinhist:5,ok:6};
 VIS.sort(function(a,b){return (o[a.e]-o[b.e])||(b.q-a.q)||a.p.localeCompare(b.p)});
 $('tb').innerHTML=VIS.slice(0,st.lim).map(function(r){return fila(r,D.indexOf(r))}).join('')||'<tr><td colspan="10" class="muted" style="padding:24px">Nada con ese filtro.</td></tr>';
 $('mas').style.display=VIS.length>st.lim?'block':'none';$('mas').textContent='Ver más ('+(VIS.length-st.lim).toLocaleString('es-MX')+' restantes)';
 var ne=Object.keys(ed).length;$('cnt').textContent=VIS.length.toLocaleString('es-MX')+' variantes'+(ne?' · '+ne+' editada'+(ne===1?'':'s'):'');$('dl').disabled=!ne}
$('cards').addEventListener('click',function(e){var b=e.target.closest('.cd');if(!b)return;st.g=b.dataset.g;st.lim=150;pinta()});
['q','pv','ina','cst'].forEach(function(i){$(i).addEventListener(i==='q'?'input':'change',function(){st.lim=150;pinta()})});
$('mas').addEventListener('click',function(){st.lim+=300;pinta()});
$('tb').addEventListener('click',function(e){if(e.target.closest('input'))return;var tr=e.target.closest('tr.f');if(!tr)return;var i=tr.dataset.i;st.open[i]=!st.open[i];pinta()});
$('tb').addEventListener('change',function(e){var t=e.target;if(!t.classList.contains('nv'))return;var k=t.dataset.k,v=parseFloat(String(t.value).replace(/[$,\s]/g,''));
 var r=D.filter(function(x){return x.k===k})[0],s=r?sug(r):null;
 if(isNaN(v)||v<0||(s!=null&&Math.abs(v-s)<0.005)){delete ed[k]}else{ed[k]=Math.round(v*100)/100}save();pinta()});
function csv(rows){return '﻿'+rows.map(function(r){return r.map(function(c){c=String(c==null?'':c);return /[",\n]/.test(c)?'"'+c.replace(/"/g,'""')+'"':c}).join(',')}).join('\r\n')}
function baja(n,t){var a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/csv;charset=utf-8'}));a.download=n;document.body.appendChild(a);a.click();a.remove()}
$('dl').addEventListener('click',function(){var rows=[['SKU','PRODUCTO','VARIANTE','COSTO EN SHOPIFY','PROMEDIO','COSTO NUEVO']];
 D.forEach(function(r){if(r.k&&ed[r.k]!=null)rows.push([r.k,r.p,r.v,r.cs,r.pm,ed[r.k]])});baja('COSTOS_EDITADOS___HOYF__.csv',csv(rows))});
$('dla').addEventListener('click',function(){var rows=[['SKU','PRODUCTO','VARIANTE','PROVEEDOR','ACTIVO','STOCK','COSTO EN SHOPIFY','COMPRAS','ULTIMO LOTE','COSTO ULTIMO LOTE','PROMEDIO','DIFERENCIA','ESTADO','COSTO NUEVO']];
 VIS.forEach(function(r){rows.push([r.k,r.p,r.v,r.pr,r.st?'si':'no',r.q,r.cs,r.n,r.ul?r.ul[0]:'',r.ul?r.ul[1]:'',r.pm,(r.cs!=null&&r.pm!=null)?(r.cs-r.pm).toFixed(2):'',EST[r.e][0],nuevo(r)])});baja('COSTO_POR_ARTICULO___HOYF__.csv',csv(rows))});
pinta();
</script></body></html>'''

out = (PAGE.replace('__CORTE__', CORTE)
       .replace('__PROVS__', ''.join('<option>%s</option>' % H.escape(p) for p in PROVS))
       .replace('__NORD__', str(len(ORD))).replace('__NCOMP__', str(len(ORD) - len(EN_CAMINO & set(ORD))))
       .replace('__HOYF__', HOY.isoformat())
       .replace('__DATA__', json.dumps(filas, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')))
open(os.path.join(REPO, 'costos.html'), 'w', encoding='utf-8').write(out)
json.dump(filas, open(os.path.join(REPO, 'datos', 'precios', 'costo_por_articulo.json'), 'w'),
          ensure_ascii=False, separators=(',', ':'))
# Para el listado en Excel (scripts/listado_costos.py): las mismas filas con el id de inventario
# de Shopify, y las compras que no se pudieron colgar de ningun SKU.
json.dump({'corte': HOY.isoformat(), 'en_camino': sorted(EN_CAMINO & set(ORD)), 'ordenes': len(ORD),
           'filas': [dict(f, iid=v.get('iid'), precio=v.get('precio')) for f, v in zip(filas, SHOP)],
           'sin_asignar': sin_asignar},
          open(os.path.join(REPO, '.scratch', 'costo_listado.json'), 'w'), ensure_ascii=False)
print('costos.html: %d bytes | ordenes %d | siguen en camino (promedia solo lo que ya llego de ellas): %s' % (
    len(out.encode()), len(ORD), ', '.join(sorted(EN_CAMINO & set(ORD)))))
