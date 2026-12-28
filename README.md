# GridoPlanner Labs 3.0.7

Planificación semanal, costos de reposición y stock/cámara.

## Actualización 3.0.7 sobre 3.0.6

Cambios limitados a Completar productos del stock y sus validaciones. El cálculo del pedido,
los pallets, las reglas comerciales y la capacidad de cámara no se modifican.

### Instalación

1. Hacé una copia de seguridad de tu repositorio y del Maestro actual.
2. Extraé completamente el ZIP. Dentro de `repositorio` están los archivos para actualizar.
3. Subí su contenido a la raíz del repositorio, conservando las carpetas `ui`, `core` y `tests`.
   `productos.py` va dentro de `ui`; `alta_productos.py` y `version.py` van dentro de `core`.
   No muevas esos archivos a la raíz. No subas la carpeta `repositorio` como una carpeta nueva.
4. Confirmá los cambios en GitHub. Al recargar la aplicación debe decir **Labs 3.0.7**.
5. No hay que borrar archivos ni reemplazar `data/`. Este ZIP no incluye datos, carritos,
   maestros, credenciales ni configuraciones privadas.

### Qué probar

En Planificación → Stock y cámara → Completar productos del stock, elegí un pendiente.
Para revisar uno ya asociado, marcá “Revisar equivalencias de un producto existente”.

- **Se vende entero:** envases por bulto/pack y peso. Cada envase cuenta como una unidad.
- **Se vende completo y también por unidades sueltas:** envases por bulto/pack,
  unidades por envase y peso. Por ejemplo, 6 cajas de 10 = 60 unidades por bulto.
- **Es un sabor de helado a granel:** cajas por bulto/pack y kilos por caja.
- Para cada nombre de SmartFran, indicá cuántos envases individuales, unidades sueltas
  o cajas de helado representa una cantidad de 1. Las equivalencias conocidas aparecen
  precargadas, incluso si ese nombre no está en el stock actual. Las desconocidas quedan
  en cero hasta que las completes; si el nombre dice x10 o x20 se muestra una sugerencia,
  que no se guarda automáticamente.
- Revisá el resumen, ingresá el PIN y guardá. Después regenerá Stock, Pedido y Costos.
  Volvé a abrir el producto y verificá que las cantidades se conservaron.

Frambuesas: 24 envases por bulto, 2,88 kg; cada cantidad de stock representa 1 envase.
Palitos: cada nombre puede representar 1, 10 o 20 unidades, según su presentación real.
Granel: una caja de 7,8 kg puede equivaler a un bulto; confirmá tu presentación de compra.

Se reutilizan Productos y Aliases del Maestro, sin una segunda tabla de equivalencias.
El editor sigue partiendo de productos presentes en el archivo de stock: el alta directamente
 desde el Carrito no forma parte de esta actualización.

Prueba sintética del nuevo editor, sin GitHub ni datos privados:
`python -m unittest discover -s tests -p test_editor_307.py -v`


## Ejecutar

Instalar requirements.txt y ejecutar `streamlit run app.py`.
Configurar GITHUB_TOKEN, GITHUB_REPO y GITHUB_BRANCH en secrets de Streamlit.
No publicar secrets.toml.

## Datos operativos

- data/Maestro_Productos_Grido.xlsx: productos, presentaciones/alias, exclusiones y configuración.
- data/Modelo_de_Carrito.xlsx: catálogo vigente e historial interno _GP_Historial. Se conserva sin cambios en esta versión.
- data/Omisiones_Futuros_Pedidos.csv: archivo anterior, solo leído mientras haya omisiones pendientes de clasificar. La app ya no lo escribe; al completar la revisión queda ignorado. No borrarlo antes de terminar.
- data/Historial_Valorizaciones_Stock.csv: registros anteriores intactos; no se recalculan retroactivamente.

## Equivalencia única

Compra Mínima = presentaciones base por bulto. Unidades por presentación base = contenido de esa base.
Alias Unidad equivale a una unidad; alias Caja/pack usa Pack Detectado como unidades contenidas;
alias Presentación base equivale a una base. No leer gramos/litros como cantidad de unidades.
Unidades por bulto se deriva, no se almacena duplicado.
Crocante: 6 bases por bulto, 8 unidades por base. Alfajor: 6 y 6. Palitos: 10 y 10.
Productos cerrados: base individual, 1; caja sin TACC x12: 12 individuales, no una sola.
El motor aplica una única función a stock, ventas y tránsito. La cámara también calcula el físico con el Maestro.
Un dato conocido pero incompleto no se sustituye por Compra Mínima: se pide revisión.

## Estados y sugerencias (3.0.4)

En Pedido solo se muestran sugerencias para excluir procedentes de los posibles faltantes del análisis. No se muestra el catálogo completo como pendiente. Se omiten de las sugerencias los excluidos, discontinuados y omisiones anteriores. No tener ventas no implica excluir automáticamente.
Seleccionar uno o varios candidatos y pulsar EXCLUIR SELECCIONADOS los excluye de todos los análisis. Desaparecen de las sugerencias; se puede continuar con otros sin generar de nuevo entre guardados. Recalcular al terminar.
No hay selector de Activo/Discontinuado ni editor general de estados en la interfaz.

Una lista de consulta, contraída por defecto, separa:
- Excluidos: fuera de pedidos, simulaciones, stock/cámara y costos.
- Discontinuados: sin compra, conservan stock, tránsito, equivalencias y costos de sus ventas.
- Omisiones anteriores aún en el CSV: conservan su efecto anterior, fuera de pedidos/costos pero presentes en stock/cámara. No se pide reclasificarlas ni se convierten silenciosamente en exclusiones generales.

Los estados guardados en el Maestro se conservan. Las nuevas exclusiones se guardan allí, con control de SHA. El CSV anterior se lee solo cuando corresponde por compatibilidad; no se escribe. Las reactivaciones y discontinuaciones se acuerdan fuera de la app y se aplican sobre el Maestro vigente.
La columna Estado en Productos es la autoridad. Para artículos sin ficha se usa Estado en Exclusiones, sin inventar códigos ni equivalencias. Activo/Excluir se mantienen sincronizados por compatibilidad. Ausencia en Carrito no implica discontinuación.
Las altas y asociaciones siguen en Stock y cámara → Completar productos. No se agrega otro gestor.

## Productos nuevos

Stock y cámara → Completar productos. Confirmar bases por bulto, unidades por base y presentación
de cada nombre. La vista previa muestra el factor; se guarda una sola definición en el Maestro.
También se puede revisar un producto existente desde ese mismo panel. Si cambia el contenido del
pack, revisar la equivalencia; cambios de precio no modifican estos datos.

## Capacidad

La referencia 980,98 proviene de un stock anterior expresado en bultos SmartFran, no de una medición.
Debe revisarse bajo el nuevo criterio. Bultos de packs diferentes tampoco son una medición en m³.
Los registros históricos de cámara conservan su criterio original.

## Pruebas

`python -m unittest discover -s tests -v`
Las pruebas que requieren informes privados se habilitan con GRIDO_DATOS_PRUEBA.
No escriben en GitHub. El adaptador tests/app_interfaz_local.py permite comprobar la UI con guardados en memoria.

## Criterio de desarrollo

Una fuente por dato y una regla compartida. Historial conservado. Las tareas excepcionales se resuelven
internamente; no se agregan botones permanentes para migraciones de una sola vez.

## Corrección 3.0.1

La cantidad sugerida depende del stock, ventas, semanas configuradas y equivalencias del Maestro. Las restricciones del Carrito (disponibilidad, máximos, mínimos y múltiplos) solo generan advertencias. Un código ausente, precio pendiente o presentación para revisar no reduce la cantidad a cero. Los cambios de nombre por sí solos no bloquean ni descartan un costo histórico. Los cambios físicos de peso/cubicaje siguen marcados para revisar; no se modifican equivalencias automáticamente.

El archivo de importación al proveedor requiere que sus códigos existan en la plantilla: si faltan, se informa el problema sin quitar productos del informe de pedido.

## Correcciones 3.0.2

Formato monetario compartido para los Excel de Pedido, Stock y Carrito de importación. La capacidad de cámara se guarda desde Stock y cámara en Configuración del Maestro con control de versión. Las omisiones permiten selección múltiple o sucesiva sin perder candidatos; las descargas anteriores se invalidan y se recalcula al terminar. No cambian las fórmulas de compra.

## Correcciones 3.0.3

Estados unificados en el Maestro y revisión de omisiones anteriores. Se retira el cartel de omitidos en Costos. Selectores de estados con texto en español. Detalle de costos y productos sin cobertura se descargan en Excel, con importes numéricos y formato $.
Las advertencias de referencias históricas de stock/cámara solo consideran productos con stock o tránsito distinto de cero (se comprueban separados, incluso si se compensan). En Costos permanecen para ventas que usan referencias históricas. No se borra el historial.

La fórmula de pedido para productos activos no cambia. Se preservan las advertencias del Carrito sin aplicar mínimos, máximos ni disponibilidad a las cantidades. Pallets queda pendiente.

Pruebas adicionales: `GRIDO_DATOS_PRUEBA=/carpeta PYTHONPATH=. python tests/comprobar_estados_303.py` y `python tests/comprobar_bugs_302.py` con el mismo entorno. El archivo de datos de prueba no se distribuye.

## Corrección 3.0.4

Se sustituye el panel de administración de 3.0.3 por sugerencias del análisis y consulta de estados. Se retira la revisión inicial obligatoria. No modifica las decisiones guardadas, las fórmulas ni los datos de la cámara. Los cambios de 3.0.3 permanecen salvo la interfaz y el requisito de reclasificar omisiones.

## Stock físico y tránsito (3.0.5)

Stock y cámara → GENERAR INFORME COSTO STOCK muestra una tabla y agrega al Excel la hoja Stock y tránsito: stock físico, tránsito registrado y suma de ambos, en bultos y kilos. No incluye el pedido sugerido. No requiere Mix ni bajas.
El detalle por producto incluye las mismas columnas. Se reutilizan las conversiones del Maestro; no se cambia el cálculo del pedido ni la capacidad de cámara.
Peso: se prioriza Peso Compra (kg) del Maestro; si falta se usa la referencia del Carrito, actual o histórica, siempre que no esté pendiente una revisión de presentación. Se informa el peso utilizado, origen y fecha. Son kilos calculados según referencias, no un pesaje físico.
Si falta equivalencia o peso, aparece Datos pendientes y Subtotal conocido. Una conversión de unidades no confirmada impide generar el informe con un mensaje para completarla. Los negativos se conservan y las sumas usan la precisión completa; se muestran bultos sin decimales y kilos con dos.
El alcance es el mismo del informe de stock anterior: respeta configuración y exclusiones generales. El valor monetario existente conserva físico + tránsito y no recalcula el historial.


## Pallets: primera prueba (3.0.6)

Generar el pedido y abrir Pallets. Cargar carrito à la carte y plantilla por bases.
La búsqueda compara las modalidades en conjunto sin alterar el pedido original.
Las propuestas se descargan para revisar: no son archivos de importación al proveedor.

- Bases completas por familia y por pallet, mezclando productos de esa familia. Ocupación 90–100%.
- À la carte busca 100%. Menos de 99,9% se marca por completar; no se considera terminado.
- Chocolate Dubai: 3 bultos por modalidad en TODO el pedido, no 3 por pallet.
- La lista de topes es editable y se guarda en la hoja Límites Pallets del Maestro, con control de conflictos.
  Vacío significa sin tope especial y cero significa no comprar por esa modalidad.
- Máximo inicial de pallets: 2; editable hasta 3.
- Cobertura inicial mínima al postergar: 1 semana al recibir. Máxima para agregar:
  semanas objetivo del Maestro + 1. Ambas editables. No se agrega a productos sin ventas.
  La cantidad original puede superar el máximo por redondeo: se conserva como alternativa, sin agregar más.
- Stock ya incluye tránsito. Se descuenta una sola vez el tiempo de reposición.
- Topes de producto pueden impedir cumplir el piso de cobertura; se muestra lo no comprado.
- No incorpora automáticamente disponibilidad, mínimos ni múltiplos del carrito.
- Costos de ambas modalidades: precios à la carte, solo referencia. Flete inicial 0:
  ingresar el importe real si se quiere incluirlo en la comparación económica.
- Se penaliza postergar por precio × (2 + 4 / (1 + cobertura actual)), agregar por precio,
  y cada pallet por su flete. A igual penalización se busca mayor ocupación.
  Es una política inicial para probar; no un cálculo de pérdidas reales.
- Búsqueda matemática con SciPy, sin IA ni servicios externos. Hasta 12 segundos por etapa
  y escenario, con tolerancia relativa 0,1%. Si vence el tiempo se muestra una solución válida
  y se avisa que no hay garantía de la mejor combinación.
- La plantilla reconocida usa FRAN 1, familias S3:S12 y cantidades Y3:Y12; productos A/K/L
  de filas 3–132. Las fórmulas de cubicaje se resuelven contra MATERIALES.
  Si el proveedor cambia el formato, revisar el lector; no se usan las reglas antiguas ocultas.
- Productos discontinuados/excluidos y omisiones vigentes quedan fuera.
  Códigos solicitados ausentes del carrito à la carte se avisan para revisión.

Pruebas: unittest discover -s tests.
La prueba de pantalla de pallets usa PALLETS_DATOS_PRUEBA con los archivos privados de ejemplo;
no se distribuyen esos datos en la actualización.
