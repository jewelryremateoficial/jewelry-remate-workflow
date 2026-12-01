# Actualización diaria de ordenes.html — proceso fijo

REGLA CERO: NO cambiar diseño, lógica, secciones ni fórmulas de ordenes.html. Esta rutina SOLO
refresca datos de Shopify (ventas, stock, rebajas) y hace push. Las reglas fijas de Eduardo están
en la memoria (reglas-centro-ordenes) y en el encabezado de scripts/build_ordenes.py.

## Datos a refrescar (vía MCP de Shopify) → guardar en un directorio de trabajo (SCRATCH):

1. **Ventas 60 días** (2 consultas ShopifyQL, guardar el resultado JSON tal cual):
   - `FROM sales SHOW net_items_sold, gross_sales, discounts, net_sales GROUP BY product_variant_sku, product_title, product_variant_title WHERE product_vendor = 'HAIFENG' SINCE -60d UNTIL today ORDER BY net_items_sold DESC LIMIT 1000` → `sales_HAIFENG.json`
   - Igual pero `WHERE product_vendor != 'HAIFENG'` y con `product_vendor` **como PRIMER campo del
     GROUP BY** → `sales_OTROS.json`. El orden importa: `build_ordenes.py` lee ese archivo por
     posicion (sku=1, title=2, variant_title=3, net_items_sold=4), asi que el GROUP BY debe ser
     `product_vendor, product_variant_sku, product_title, product_variant_title`. Si el vendor va
     al final, el SKU se lee del titulo, no cruza nada y las ventas salen a la mitad sin avisar.
2. **Ventas 90 días**: mismas dos consultas con `SINCE -90d` → `sales90_HAIFENG.json`, `sales90_OTROS.json`
   **Subir el LIMIT a 3000 en la de 90d de OTROS.** Al 18 nov 2026 esa consulta devuelve 1,010
   renglones, y con `LIMIT 1000` se queda justo en 1000 sin avisar que corto. Como viene ordenada
   por piezas DESC, lo que se pierde son los de 1 o 2 ventas, que es justo lo que decide si un
   producto cuenta como estancado o no. Si `rowCount` sale exactamente igual al LIMIT, corto.
3. **Catálogo completo** → `vp_001.json`, `vp_002.json`, … (bloques de 250 variantes).
   Al 16 nov 2026 la API YA NO deja `productVariants(first:250)`: el tope de cualquier conexión
   es 100, y `Product.featuredImage` y `ProductVariant.barcode` quedaron deprecados y los rechaza.
   Se baja por PRODUCTOS, de 100 en 100 (unas 26 páginas), y se convierte al formato de siempre:
   `query{ products(first:100, after:"<cursor>"){ pageInfo{hasNextPage endCursor} nodes{ id title vendor status handle createdAt updatedAt productType featuredMedia{preview{image{url(transform:{maxWidth:120,maxHeight:120})}}} variants(first:100){ nodes{ id title sku price compareAtPrice inventoryQuantity createdAt updatedAt position taxable } } } } }`
   Cada página pesa ~80 KB, así que el conector la guarda sola en un archivo y de ahí se copia.
   Luego se aplana a `{"data":{"productVariants":{"nodes":[{…, "product":{id,title,vendor,status,featuredImage:{url}}}]}}}`.
   (si alguna página llega inline en vez de guardarse, repetirla agregando `descriptionHtml` para
   que pase el límite y se guarde en archivo)
4. **Línea por línea 60d para rebaja** (bulk): mutación `bulkOperationRunQuery` con
   `{ orders(query:"created_at:>=<HOY-60d>") { edges { node { id createdAt lineItems { edges { node { sku quantity originalUnitPriceSet{shopMoney{amount}} discountedUnitPriceSet{shopMoney{amount}} } } } } } } }`
   → esperar COMPLETED, descargar el url con curl → `lineitems60.jsonl`
5. **Productos nuevos (edad)**: `products(query:"created_at:>=<HOY-90d>")` con id/createdAt/publishedAt/status.
   **`build_ordenes.py` solo lee `newprods_1.json` y `newprods_2.json`**, pero al 18 nov 2026 la
   consulta ya sale en 4 páginas de 100 (313 productos). Hay que juntar TODAS las páginas y
   partirlas a la mitad en esos dos archivos, con la forma `{"nodes":[...]}`. Si se deja una página
   fuera, esos productos salen como viejos (90+ días) y se cuelan a "estancados" sin haber tenido
   tiempo de venderse.
6. **Costos**: correr `scripts/dump_costs.py` (lee los Excel de ~/Downloads/TABLAS DE PRECIOS y el historial). Si los Excel no están disponibles, usar el `scripts/costs.json` guardado (los costos no cambian a diario). Igual `transit_base.json`.

## Generar y publicar:

7. Ajustar en `scripts/build_ordenes.py`: SCRATCH (directorio con los archivos), CORTE y HOY (fecha del día).
8. `python3 scripts/build_ordenes.py` → escribe `ordenes.html` en la raíz del repo.
9. Verificar que el HTML generado pese ~1.2 MB y abra sin errores.
10. `git add ordenes.html && git commit -m "Actualización diaria de datos <fecha>" && git push origin main`

Notas: el vendor `M0LLY` se normaliza a MOLLY. COCO ZHANG no es proveedor activo. Las órdenes en
camino que Eduardo sube viven en su navegador (localStorage) — no se tocan con la actualización.

## Ventas recuperadas (variantes recreadas) — `scripts/ventas_recuperadas.json`

Cuando en Shopify se le agregan opciones a un producto que estaba en "Default Title", el panel
BORRA la variante y crea una nueva. Las ventas viejas quedan atadas a la variante borrada, así que
ShopifyQL las reporta de menos o no las reporta. El producto parece que no vendió y no se sugiere
pedirlo. `build_ordenes.py` corrige esas ventas leyendo `scripts/ventas_recuperadas.json`.

Para regenerarlo (revisar cada 2–3 semanas, o cuando Eduardo agregue variantes nuevas):

1. Sumar piezas por SKU desde `lineitems60.jsonl` (detalle real de pedidos).
2. Comparar contra las ventas de ShopifyQL (`sales_HAIFENG.json` + `sales_OTROS.json`).
3. Quedarse solo con los SKU donde el detalle es MAYOR que ShopifyQL.
4. **Descartar los que tengan devolución.** ShopifyQL resta devoluciones y hace bien; esa
   diferencia NO es historial perdido. Consulta:
   `FROM sales SHOW net_items_sold, returns GROUP BY product_variant_sku WHERE product_variant_sku = '...' OR ... SINCE -60d UNTIL today`
   Se descarta si `returns` != 0. Si el SKU no aparece en el resultado, la variante fue borrada
   (ese SÍ cuenta).
5. **Confirmar que la variante fue recreada**: su `createdAt` debe ser POSTERIOR al del producto.
   `productVariants(query:"sku:... OR sku:...") { nodes { sku createdAt product { createdAt } } }`
6. Guardar los sobrevivientes en `ventas_recuperadas.json` bajo `"ventas": {sku: piezas_reales}`.

Al 26 ago 2026 son 9 SKU. Las filas corregidas salen con un asterisco naranja junto a la venta.

## Shop and Cross y lo pagado — `scripts/dump_informe.py` (24 nov 2026)

`datos/precios/informe_2026.json` (aduana por orden, cajas pagadas y lo realmente pagado) ya NO
se llena a mano. Se baja el INFORME DE INVERSION 2026 del Drive como texto a `.scratch/informe.txt`
y se corre `python3 scripts/dump_informe.py`, luego `dump_inversion_mes.py` y `build_precios.py`.
El script valida renglon por renglon y compara contra lo guardado antes de escribir: las ordenes
cerradas deben salir identicas. Si un renglon no cuadra, no escribe nada.

## Que ya llego de una orden en camino (regla de Reyna, 24 nov 2026)

**Mandan los colores de la ODC.** Verde = ya llego. Rojo = no llego / cancelado (sale de "en
camino" y se anota en `datos/no_llegaron.json`). Cualquier otro color = sigue en camino.

1. Bajar cada ODC con `spreadsheets.get`, `includeGridData`, rango `ODC!A1:L<n>` y los campos
   `formattedValue` + `effectiveFormat.backgroundColor`. Pesa mas de 200 KB, asi que el
   conector la guarda sola en un archivo; copiarla a `.scratch/odc24/<ORDEN>.json`.
2. `python3 scripts/odc_colores.py .scratch/odc24/*.json` — cuenta por color y cuadra la suma
   de los renglones contra el TOTAL ODC del encabezado.
3. `python3 scripts/transito_desde_odc.py` — reescribe esas ordenes en `transit_base.json`.

**Ordenes cerradas a mano** (`datos/ordenes_cerradas.json`, 1 dic 2026): cuando Reyna dice que una
orden "ya llego completa" aunque la hoja no este toda en verde, se anota ahi. Todo lo que no esta
en rojo se da por llegado y nada queda en camino; `parciales` guarda los SKU que llegaron con menos
piezas de las pedidas (HAIFENG121026: PULSERA CLIC H SILVER WHITE, 8 de 12).

**El cruce contra EasyScan.** En Shopify: EasyScan -> Reports & analytics -> Activity logs ->
pestana *Inventory reports*. Cada subida trae fecha, productos, piezas y la nota de quien subio
y de que orden ("CELESTECYNTHIA180926"). No se puede leer por API (es un iframe de es.506.io):
se ve en el navegador, o se exporta a CSV desde ahi.
Un renglon VERDE en la hoja que todavia NO se subio en EasyScan se queda en camino (lista en
`datos/verde_sin_subir.json`): si se diera por llegado, esas piezas no estarian ni en stock ni
en camino y la orden sugerida las volveria a pedir. Para detectarlos: verdes cuyo SKU no subio
de stock entre el catalogo anterior y el de hoy.

## Costo por articulo — `scripts/build_costos.py` -> `costos.html`

Necesita `.scratch/costos_shopify.json` (por variante: sku, costo = inventoryItem.unitCost,
producto, variante, proveedor, estatus, stock; se baja con la misma paginacion de productos
agregando `inventoryItem{ id unitCost{amount} }`). Se corre despues de `build_precios.py`.

Reglas del promedio (Reyna, 27 nov 2026: "cada producto que entra tienes que promediar el costo
por articulo"): pesado por piezas; entra CADA RENGLON QUE YA LLEGO, aunque su orden siga en camino
(`arrived` en `transit_base.json` = verde en la ODC y subido a Shopify); mientras la orden no
cierre lleva la aduana estimada. No promedian lo que sigue en camino, los renglones en ROJO de la
ODC (`datos/no_llegaron.json`) ni los que vienen a $0. Cada vez que se actualiza una ODC hay que
volver a correr esto y aplicar en Shopify lo que salga en la lista 2.

### El listado en Excel — `scripts/listado_costos.py` (26 nov 2026)

`python3 scripts/listado_costos.py` despues de `build_costos.py` (lee `.scratch/costo_listado.json`).
Deja `informes/COSTO_PROMEDIO_POR_SKU_<fecha>.xlsx` con: Resumen, Todos los SKU (cada variante de
Shopify con su promedio y si lo tiene o no), Historial de compras (un renglon por compra),
Para cambiar en Shopify (trae el ID de inventario para aplicar el costo), Sin promedio (por que no
se puede promediar) y Compras sin asignar (renglones de la tabla de precios sin SKU, o con un SKU
que ya no existe en Shopify). No se cambia ningun costo en Shopify sin el visto bueno de Reyna.

Las cuatro listas que pidio Reyna (hojas 1 a 4): ya costeados con el promedio / falta actualizar /
sin costo promedio / productos nuevos de las compras nuevas (en camino o de los ultimos 45 dias),
a los que se les pone el costo aunque sea de una sola compra. Un producto nuevo que la ODC trae
sin SKU se cuelga por NOMBRE solo si coincide exacto con un producto de Shopify de una sola
variante. La hoja "Cambio masivo" (y `.scratch/cambio_masivo.json`) es lo que se aplicaria con
`inventoryItemUpdate`; no entran los que ya traen costo y solo vienen en una orden en camino.

### Cambio masivo del 26 nov 2026

Se aplicaron 455 costos con `inventoryItemUpdate` (40 por llamada, con alias) y se comprobo
volviendo a bajar el catalogo (`.scratch/cat26` antes, `.scratch/cat26b` despues).
`python3 scripts/analisis_cambio_costos.py` deja `informes/ANALISIS_CAMBIO_MASIVO_COSTOS_<fecha>.xlsx`
y el registro `datos/cambio_masivo_costos_26nov2026.json` (costo antes, nuevo y motivo de cada uno).
Las variantes sin compra propia toman el costo de su hermana: `datos/costos_por_hermano_26nov2026.json`.
