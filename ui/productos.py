"""Asistente para completar datos del Maestro desde Stock y cámara."""
import hashlib
import re
import pandas as pd
import streamlit as st
import motor
from core.alta_productos import (catalogo_carrito, pendientes_stock,
                                ordenar_candidatos, preparar_producto, guardar_producto, positivo)


def render_completar_productos(github, stock_path, maestro_path, carrito_path, admin_pin):
    try:
        pendientes = pendientes_stock(stock_path, maestro_path, carrito_path)
        catalogo = catalogo_carrito(carrito_path)
    except Exception as exc:
        st.warning(f'No pude revisar los datos pendientes del Maestro: {exc}')
        return
    with st.expander(f'Completar productos del stock · {len(pendientes)} pendientes', expanded=False):
        revisar_historicos = st.checkbox('También quiero revisar asociaciones con costo histórico', key='revisar_asociaciones_historicas_290')
        revisar_todos = st.checkbox('Revisar equivalencias de un producto existente', key='revisar_equivalencias_300')
        if revisar_historicos or revisar_todos:
            pendientes = pendientes_stock(stock_path, maestro_path, carrito_path, incluir_historicos=revisar_historicos, revisar_todos=revisar_todos)
            st.caption('Estas asociaciones se conservan y no requieren cambios por estar ausentes del Carrito. Revisalas solo si identificaste un código de reemplazo real.')
        if not pendientes:
            st.success('Los productos detectados tienen ficha, código de compra y costo conocido, actual o histórico.')
            return
        st.caption('Vinculá cada producto con su artículo del Carrito. El precio se seguirá leyendo del Carrito; el costo del stock se calcula con la equivalencia que confirmes.')
        st.dataframe(pd.DataFrame([{'Producto': p['producto'], 'Código actual': p['codigo'],
                                    'Pendiente': p['motivo']} for p in pendientes]),
                     hide_index=True, use_container_width=True)
        maestro_bytes, carrito_bytes = maestro_path.read_bytes(), carrito_path.read_bytes()
        version = hashlib.sha256(maestro_bytes + carrito_bytes + stock_path.read_bytes()).hexdigest()[:16]
        nombres = [p['producto'] for p in pendientes]
        elegido = st.selectbox('Producto a completar', nombres, index=None,
                              placeholder='Elegí un producto pendiente', key=f'alta_producto_{version}')
        if elegido is None:
            return
        pendiente = next(p for p in pendientes if p['producto'] == elegido)
        prefijo = 'alta_' + version + '_' + hashlib.sha256(elegido.encode()).hexdigest()[:12]
        candidatos = ordenar_candidatos(elegido, catalogo)
        etiquetas = [f"{a['codigo']} · {a['descripcion']}" for a in candidatos]
        seleccion = st.selectbox('Artículo del Carrito', range(len(candidatos)),
                                 format_func=lambda i: etiquetas[i], index=None,
                                 placeholder='Buscá por nombre o código', key=prefijo+'_articulo')
        st.caption('Las opciones se ordenan por parecido del nombre. Revisá sabor, marca y presentación antes de elegir. Si no está, actualizá el Carrito desde Administración → Actualizar archivos.')
        if seleccion is None:
            return
        articulo = candidatos[seleccion]
        precio = articulo['precio']
        st.write(f"**Artículo elegido:** {articulo['descripcion']} · Código {articulo['codigo']}")
        if not positivo(precio):
            st.warning('Este artículo no tiene precio válido. Actualizá el Carrito antes de vincularlo.')
            return
        precio_visible = f"{precio:,.2f}".replace(',', '#').replace('.', ',').replace('#', '.')
        st.write(f'**Precio del bulto en el Carrito:** $ {precio_visible}')
        st.caption('La compra mínima y el múltiplo del Carrito son restricciones de compra. No indican cuántas presentaciones contiene el bulto.')
        minima_actual = int(pendiente['minima']) if positivo(pendiente['minima']) else 0
        # Cambiar de artículo exige volver a revisar sus datos particulares.
        campos = prefijo + '_' + str(seleccion)
        st.markdown('#### 1. ¿Cómo se vende este producto?')
        formas = ['Se vende entero', 'Se vende completo y también por unidades sueltas',
                  'Es un sabor de helado a granel']
        tipo_actual = pendiente['tipo']
        inicial = (2 if tipo_actual == 'Sabor 7,800 kg' else
                   1 if tipo_actual in ['Fraccionable', 'Palito especial', 'Palito'] else
                   0 if tipo_actual == 'Producto cerrado' else None)
        forma = st.selectbox('¿Cómo se vende este producto?', formas,
                             index=inicial, placeholder='Elegí una opción', key=campos+'_forma')
        st.caption('Entero: pizza, Crocantino o pote de frambuesas. Completo y suelto: palitos o bombones. Granel: sabores de helado.')
        if forma is None:
            return
        granel = forma == formas[2]
        fraccionado = forma == formas[1]
        # Los tipos internos existentes se conservan cuando pertenecen al mismo caso.
        tipo = ('Sabor 7,800 kg' if granel else
                tipo_actual if fraccionado and tipo_actual in ['Fraccionable', 'Palito especial', 'Palito'] else
                'Fraccionable' if fraccionado else 'Producto cerrado')
        campos += '_' + str(formas.index(forma))
        st.markdown('#### 2. ¿Cómo viene la compra?')
        minima = st.number_input('¿Cuántas cajas vienen en un bulto/pack de compra?' if granel else
                                 '¿Cuántos envases vienen en un bulto/pack de compra?',
                                 min_value=0, value=minima_actual, step=1, key=campos+'_minima')
        unidades_actuales = pendiente.get('unidades_base')
        unidades_base = 1
        if fraccionado:
            unidades_base = st.number_input('¿Cuántas unidades contiene cada envase?', min_value=0,
                value=int(unidades_actuales) if positivo(unidades_actuales) else 0,
                step=1, key=campos+'_unidades_base')
        peso_carrito = float(articulo['peso']) if positivo(articulo['peso']) else 0.0
        st.caption(f'Peso total del bulto/pack informado en el Carrito: {peso_carrito:g} kg.' if peso_carrito else
                   'El Carrito no informa un peso válido. Completalo antes de guardar.')
        if granel:
            peso_caja = st.number_input('¿Cuántos kilos contiene cada caja?', min_value=0.0,
                value=peso_carrito / minima_actual if minima_actual else peso_carrito,
                step=0.01, format='%.3f', key=campos+'_peso_caja')
            peso = peso_caja * minima
        else:
            peso = st.number_input('Peso total del bulto/pack de compra (kg)', min_value=0.0,
                value=peso_carrito, step=0.01, format='%.3f', key=campos+'_peso')
        st.markdown('#### 3. ¿Cómo aparece en SmartFran?')
        unidad = 'cajas de helado' if granel else 'unidades sueltas' if fraccionado else 'envases individuales'
        st.caption(f'Para cada nombre, indicá cuántas {unidad} representa una cantidad de 1. Las equivalencias guardadas aparecen completas.')
        aliases = motor.load_aliases(maestro_path)
        asociados = aliases[aliases['Producto Base'].eq(elegido)]
        # Incluir los nombres de Ventas y los que no aparecen en este stock.
        nombres_por_clave = {motor.normalize(n): n for n in asociados['Alias Detectado']}
        nombres_por_clave.update({motor.normalize(n): n for n in pendiente['nombres']})
        nombres = sorted(nombres_por_clave.values())
        presentaciones = {}
        resumen_aliases = []
        for i, nombre in enumerate(nombres):
            existente = asociados[asociados['Alias Normalizado'].eq(motor.normalize(nombre))]
            contenido = 0
            if not existente.empty:
                fila = existente.iloc[0]
                tipo_alias = motor.normalize(fila['Tipo Presentación'])
                if 'unidad' in tipo_alias:
                    contenido = 1
                elif 'caja' in tipo_alias or 'pack' in tipo_alias:
                    contenido = float(fila['Pack Detectado']) if positivo(fila['Pack Detectado']) else 0
                elif tipo_alias in ['presentacion base', 'producto cerrado', 'sabor 7 800 kg']:
                    contenido = float(unidades_actuales) if positivo(unidades_actuales) else 0
            st.markdown(f'**{nombre}**')
            if not contenido:
                sugerencia = re.search(r'\bx\s*(\d+)\b', nombre, re.IGNORECASE)
                if sugerencia:
                    st.caption(f'El nombre sugiere {sugerencia.group(1)} unidades. Revisalo y completá la cantidad para confirmarlo.')
            cantidad = st.number_input(f'Una cantidad de 1 representa… ({unidad})', min_value=0,
                value=int(contenido) if contenido == int(contenido) else 0, step=1,
                key=campos+f'_contenido_{i}', help='Ejemplo: palito individual = 1; pack x10 = 10; pack x20 = 20.')
            presentaciones[nombre] = ('Unidad', None) if cantidad == 1 else ('Caja/pack', cantidad)
            resumen_aliases.append({'Nombre en SmartFran': nombre,
                                    'Una cantidad de 1 representa': f'{cantidad} {unidad}'})
        # Construir siempre la vista previa desde los campos visibles; evita guardar
        # una propuesta vieja después de modificar el producto o su equivalencia.
        try:
            candidato, vista = preparar_producto(maestro_bytes, carrito_path, elegido,
                                                articulo['codigo'], minima, tipo, peso,
                                                nombres, presentaciones, pendiente['grupo'], unidades_base=unidades_base)
        except ValueError as exc:
            st.info(str(exc))
            return
        st.markdown('#### 4. Revisar antes de guardar')
        total = minima * unidades_base
        st.write(f"**Artículo de compra:** {articulo['codigo']} · {articulo['descripcion']}")
        st.write(f'**Cómo se vende:** {forma}.')
        if granel:
            st.write(f'**Comprás:** 1 bulto/pack = {minima} cajas de {peso_caja:g} kg; {peso:g} kg en total.')
        elif fraccionado:
            st.write(f'**Comprás:** 1 bulto/pack = {minima} envases de {unidades_base} unidades = {total} unidades sueltas.')
        else:
            st.write(f'**Comprás:** 1 bulto/pack = {minima} envases individuales; {peso:g} kg en total.')
        st.dataframe(pd.DataFrame(resumen_aliases), hide_index=True, use_container_width=True)
        st.info(f'Equivalencia: {total} {unidad} = 1 bulto. Por ejemplo, {total / 2:g} {unidad} = 0,5 bultos.')
        st.caption('Se guarda en el Maestro y se reutiliza en los próximos informes. Revisá las cantidades antes de guardar. Después, regenerá Stock, Pedido y Costos.')
        pin = st.text_input('PIN de administrador para guardar', type='password', key=campos+'_pin')
        if st.button('Guardar producto en el Maestro', type='primary', key=campos+'_guardar',
                     disabled=pin != admin_pin):
            try:
                guardar_producto(github, maestro_bytes, carrito_bytes, candidato)
            except Exception as exc:
                st.error(f'No se guardó el producto: {exc}')
                return
            for clave in ['pedido_descargas_labs', 'ultimo_analisis_snapshot', 'costos_mix_actual',
                          'informe_stock_bytes_260', 'historial_maestro', 'data_status']:
                st.session_state.pop(clave, None)
            st.session_state['mensaje_alta_producto'] = f'{elegido}: Maestro actualizado. Regenerá el informe de Stock, el Pedido y los Costos para usar los nuevos datos.'
            st.rerun()
