"""Propuestas para revisar, sin aplicar cambios al pedido ni emitir compras."""
from io import BytesIO
import hashlib
import json
import pandas as pd
import streamlit as st
from core.pallets import leer_catalogos, leer_limites, validar_limites, guardar_limites, preparar_productos, buscar_alternativa
from core.estados_productos import leer_estados
from core.presentacion import formatear_monedas_excel
from motor import normalize, load_config


def render_pallets(github, maestro_path, estado_pedido, omisiones):
    st.subheader('Propuestas de pallets · Prueba inicial')
    st.caption('Compara el armado completo. El pedido original se conserva; ninguna propuesta se aplica ni se envía automáticamente.')
    original=maestro_path.read_bytes()
    with st.expander('Límites especiales por producto',expanded=False):
        st.caption('Topes para el pedido completo de cada modalidad, no por pallet. Vacío: sin tope especial. Cero: no comprar por esa modalidad. Chocolate Dubai inicia en 3 + 3 si todavía no hay una lista guardada.')
        tabla=st.data_editor(leer_limites(original),num_rows='dynamic',hide_index=True,key='pallets_limites_editor',
            column_config={'Código Compra':st.column_config.TextColumn(),
                'Máximo bases':st.column_config.NumberColumn(min_value=0,step=1),
                'Máximo à la carte':st.column_config.NumberColumn(min_value=0,step=1)})
        if st.button('Guardar límites',key='pallets_guardar_limites'):
            try:
                guardar_limites(github,original,tabla)
                st.session_state.pop('pallets_resultados',None)
                st.success('Límites guardados en el Maestro.')
            except Exception as exc:st.error(str(exc))
        st.caption('La búsqueda usa los valores que se ven en esta tabla. Guardalos para conservarlos al reiniciar.')
    if not estado_pedido:
        st.info('Generá primero el pedido. Ese será el punto de partida para comparar alternativas.')
        return
    carta=st.file_uploader('Carrito à la carte para este armado',type=['xlsx'],key='pallets_carta')
    bases=st.file_uploader('Plantilla por bases (FRAN 1)',type=['xlsx'],key='pallets_bases')
    config=load_config(maestro_path)
    reposicion=float(estado_pedido.get('semanas_reposicion_capacidad',config.get('Tiempo de reposición',1)))
    with st.expander('Criterios de la búsqueda',expanded=False):
        max_pallets=st.number_input('Máximo de pallets a comparar',1,3,2,1,key='pallets_max')
        minimo=st.number_input('Cobertura mínima al postergar (semanas al recibir)',0.,8.,1.,.5,key='pallets_min_cobertura')
        maximo=st.number_input('Cobertura máxima para agregar (semanas al recibir)',1.,12.,float(min(12,max(1,float(config.get('Semanas objetivo',4))+1))),.5,key='pallets_max_cobertura')
        flete=st.number_input('Costo de flete por pallet ($)',0.,10000000.,0.,1000.,key='pallets_flete')
        st.caption(f'La cobertura descuenta {reposicion:g} semana(s) hasta recibir, según el pedido. Se usa Stock del informe, que ya incluye tránsito: no se suma dos veces.')
        st.caption('Primero reduce faltantes, penalizando más postergar productos de menor cobertura. Agregar tiene el costo de esa mercadería; el flete ingresado penaliza cada pallet. A igual resultado busca más ocupación. Son criterios iniciales ajustables, no una garantía de demanda futura.')
        st.caption('Bases: 90–100%. À la carte: busca 100%; si queda por debajo de 99,9%, aparece como alternativa por completar. No se agregan productos sin ventas para rellenar.')
    if minimo>maximo:
        st.error('La cobertura mínima no puede superar la máxima.');return
    if not carta or not bases:
        st.info('Cargá ambos archivos para buscar combinaciones.');return
    try:
        limites=validar_limites(tabla)
        cat,base,familias=leer_catalogos(carta.getvalue(),bases.getvalue())
        estados,_=leer_estados(maestro_path)
        productos,avisos=preparar_productos(estado_pedido['result']['pedido'],cat,base,estados,{normalize(f['producto_base']) for f in omisiones},maximo,reposicion)
    except Exception as exc:
        st.error(f'No pude preparar el armado: {exc}');return
    for aviso in avisos:st.warning(aviso)
    st.caption('Cantidades por base y cubicaje: hoja FRAN 1. Costos comparativos: precios del carrito à la carte para ambas modalidades; no se usan las listas viejas ocultas de la plantilla. Esta prueba aplica los topes especiales de arriba, sin activar automáticamente mínimos, disponibilidad ni múltiplos del carrito.')
    if not flete:st.info('Flete sin importe: se comparan cobertura y ajustes; la cantidad de pallets queda visible, pero no se calcula un ahorro de flete en pesos.')
    with st.expander('Familias reconocidas',expanded=False):
        st.dataframe(pd.DataFrame([{'Familia':f,'Bultos por base':n} for f,n in familias.items()]),hide_index=True)
    huella=hashlib.sha256(original+carta.getvalue()+bases.getvalue()+productos.to_json().encode()+json.dumps([limites,max_pallets,minimo,maximo,flete,reposicion],sort_keys=True).encode()).hexdigest()
    if st.session_state.get('pallets_huella')!=huella:
        st.session_state.pop('pallets_resultados',None)
        st.session_state['pallets_huella']=huella
    if st.button('BUSCAR ALTERNATIVAS',key='pallets_buscar'):
        resultados=[]
        escenarios=[(b,t-b) for t in range(1,max_pallets+1) for b in range(t+1)]
        progreso=st.progress(0)
        for i,(nb,nc) in enumerate(escenarios):
            progreso.progress(i/len(escenarios),text=f'Probando {nb} por bases + {nc} à la carte…')
            r=buscar_alternativa(productos,limites,nb,nc,minimo,reposicion,flete)
            if r is not None:resultados.append(r)
        progreso.empty()
        st.session_state['pallets_resultados']=sorted(resultados,key=lambda r:(r['puntaje'],r['bases']+r['carta']))
    resultados=st.session_state.get('pallets_resultados')
    if resultados is None:return
    if not resultados:
        st.warning('No encontré un armado con estos límites y coberturas. Probá ampliar el máximo de pallets o revisar las coberturas; no se cambió tu pedido.');return
    st.dataframe(pd.DataFrame([{'Opción':i+1,'Bases':r['bases'],'À la carte':r['carta'],'Bultos':int(r['resumen'].Bultos.sum()),'Agrega':r['agregados'],'Posterga/no cubre':r['postergados'],'Costo referencia':round(r['costo'],2),'Flete':r['flete'],'Revisión': 'À la carte por completar' if r['carta_por_completar'] else 'Ocupación objetivo alcanzada'} for i,r in enumerate(resultados)]),hide_index=True,use_container_width=True)
    indice=st.selectbox('Alternativa para revisar',range(len(resultados)),format_func=lambda i:f"Opción {i+1}: {resultados[i]['bases']} por bases + {resultados[i]['carta']} à la carte",key='pallets_opcion_'+huella[:12])
    r=resultados[indice]
    if not r['busqueda_completa']:st.info('Se encontró una propuesta válida dentro del tiempo de búsqueda; no se garantiza que sea la mejor combinación posible.')
    if r['carta_por_completar']:st.warning('El pallet à la carte todavía no llega al objetivo de llenado. Es una alternativa para revisar, no un armado terminado.')
    st.dataframe(r['resumen'],hide_index=True)
    st.markdown('**Qué se agrega o queda sin comprar**')
    cambios=r['cambios'];st.dataframe(cambios[cambios.Diferencia.ne(0)].sort_values(['Familia','Cobertura estimada al recibir (semanas)']),hide_index=True)
    st.caption('Diferencia negativa: se compra menos que lo sugerido, incluyendo lo que impiden los topes. La cobertura es una estimación basada en ventas promedio, no una garantía.')
    with st.expander('Productos de cada pallet',expanded=True):st.dataframe(r['detalle'],hide_index=True)
    salida=BytesIO()
    with pd.ExcelWriter(salida,engine='openpyxl') as writer:
        r['resumen'].to_excel(writer,sheet_name='Pallets',index=False)
        r['detalle'].to_excel(writer,sheet_name='Armado',index=False)
        cambios.to_excel(writer,sheet_name='Comparación pedido',index=False)
        pd.DataFrame({'Criterio':[f'Reposición estimada: {reposicion} semanas',f'Cobertura mínima: {minimo}; máxima para agregar: {maximo}',f'Flete por pallet: {flete}', 'Costos de referencia à la carte en ambas modalidades. No es un archivo para importar al proveedor.',*avisos]}).to_excel(writer,sheet_name='Criterios',index=False)
        tabla.to_excel(writer,sheet_name='Límites',index=False)
        formatear_monedas_excel(writer.book)
        for ws in writer.book:
            ws.freeze_panes='A2'
            for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=min(55,max(15,len(str(col[0].value))+3))
    st.download_button('DESCARGAR PROPUESTA PARA REVISAR',salida.getvalue(),file_name='Propuesta_Pallets.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='pallets_descargar',on_click='ignore')
