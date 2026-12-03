"""Búsqueda entera de propuestas de pallets; nunca modifica el pedido original."""
from io import BytesIO
import math
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix
from motor import normalizar_codigo_compra, normalize
from core.rutas import MAESTRO

COLUMNAS_LIMITES = ['Código Compra', 'Máximo bases', 'Máximo à la carte']


def leer_limites(contenido):
    wb = load_workbook(BytesIO(contenido), read_only=True, data_only=True)
    if 'Límites Pallets' not in wb.sheetnames:
        wb.close()
        return pd.DataFrame([['4000909', 3, 3]], columns=COLUMNAS_LIMITES)
    rows = list(wb['Límites Pallets'].values);wb.close()
    return pd.DataFrame(rows[1:], columns=rows[0]).reindex(columns=COLUMNAS_LIMITES)


def validar_limites(tabla):
    resultado = {}
    for _, r in tabla.iterrows():
        if all(pd.isna(v) or str(v).strip()=='' for v in r): continue
        codigo = normalizar_codigo_compra(r['Código Compra'])
        if codigo in ('', 'nan', 'None') or not codigo.isdigit():
            raise ValueError('Cada límite necesita un código de compra numérico.')
        if codigo in resultado: raise ValueError(f'Código repetido en límites: {codigo}')
        valores=[]
        for col in COLUMNAS_LIMITES[1:]:
            v=r[col]
            if pd.isna(v) or str(v).strip()=='': valores.append(None);continue
            v=float(v)
            if not math.isfinite(v) or v<0 or v!=int(v): raise ValueError('Los topes deben ser enteros no negativos; vacío significa sin tope especial.')
            valores.append(int(v))
        resultado[codigo]=valores
    return resultado


def guardar_limites(github, original, tabla):
    limites=validar_limites(tabla)
    actual=github.download_file_bytes(MAESTRO)
    if not actual.get('ok') or not actual.get('sha'): raise ValueError('No pude verificar el Maestro.')
    if actual['content_bytes']!=original: raise ValueError('El Maestro cambió. Recargá antes de guardar.')
    wb=load_workbook(BytesIO(original))
    if 'Límites Pallets' in wb.sheetnames: del wb['Límites Pallets']
    ws=wb.create_sheet('Límites Pallets');ws.append(COLUMNAS_LIMITES)
    for codigo, valores in limites.items():ws.append([codigo,*valores])
    b=BytesIO();wb.save(b)
    result=github.upload_bytes_file(path=MAESTRO,content_bytes=b.getvalue(),expected_sha=actual['sha'],commit_message='Actualizar límites por modalidad de pallets')
    if not result.get('ok'):raise ValueError(result.get('message','No se guardaron los límites.'))


def leer_catalogos(carta_bytes, bases_bytes):
    carta=pd.read_excel(BytesIO(carta_bytes),sheet_name='data')
    requeridas=['Codigo','Descripcion','Cubicaje','precio']
    if any(c not in carta for c in requeridas):raise ValueError('El carrito à la carte no tiene las columnas esperadas.')
    carta['codigo']=carta.Codigo.map(normalizar_codigo_compra)
    if carta.codigo.duplicated().any():raise ValueError('Hay códigos repetidos en el carrito à la carte.')
    for col in ['Cubicaje','precio']:
        carta[col]=pd.to_numeric(carta[col],errors='coerce')
    wb=load_workbook(BytesIO(bases_bytes),data_only=False)
    if 'FRAN 1' not in wb.sheetnames or 'MATERIALES' not in wb.sheetnames:
        raise ValueError('La plantilla por bases debe tener FRAN 1 y MATERIALES.')
    ws=wb['FRAN 1'];familias={}
    for row in ws.iter_rows(min_row=3,max_row=12):
        nombre=str(row[18].value or '').strip();n=row[24].value
        if not nombre or not isinstance(n,(int,float)) or n<=0 or n!=int(n):raise ValueError('No pude confirmar las cantidades por base en FRAN 1.')
        familias[nombre]=int(n)
    materiales={}
    for row in wb['MATERIALES'].iter_rows(min_row=2,values_only=True):
        if isinstance(row[0],(int,float)) and isinstance(row[3],(int,float)):
            materiales.setdefault(normalizar_codigo_compra(row[0]),float(row[3]))
    bases={}
    for row in ws.iter_rows(min_row=3,max_row=132):
        code=row[0].value
        if not isinstance(code,(int,float)):continue
        code=normalizar_codigo_compra(code);familia=str(row[10].value or '').strip();cub=row[11].value
        if isinstance(cub,str) and cub.upper().startswith('=VLOOKUP('):
            # Solo la fórmula explícita de cubicaje por código; no se ejecuta Excel.
            if 'MATERIALES!$A:$D,4,0)' not in cub.upper():raise ValueError(f'Fórmula de cubicaje no reconocida para {code}.')
            cub=materiales.get(code)
        if familia not in familias or not isinstance(cub,(int,float)) or not math.isfinite(cub) or cub<=0:
            raise ValueError(f'Revisá familia/cubicaje de {code} en FRAN 1.')
        if code in bases and bases[code] != {'familia':familia,'cubicaje':float(cub),'base':familias[familia]}:
            raise ValueError(f'Código con reglas contradictorias en FRAN 1: {code}')
        bases[code]={'familia':familia,'cubicaje':float(cub),'base':familias[familia]}
    wb.close()
    return carta.set_index('codigo'),bases,familias


def preparar_productos(pedido, carta, bases, estados, omitidos, cobertura_max, reposicion):
    filas=[];avisos=[]
    for _,r in pedido.iterrows():
        nombre=str(r['Producto']);code=normalizar_codigo_compra(r['Código Compra']);original=int(r['Packs a Comprar'])
        if estados.get(normalize(nombre)) in ('Excluido','Discontinuado') or normalize(nombre) in omitidos:continue
        if code not in carta.index:
            if original:avisos.append(f'{nombre}: {original} bultos sin código en el carrito à la carte; fuera de la propuesta, revisar disponibilidad/asociación.')
            continue
        ar=carta.loc[code];precio=ar['precio'];cub=ar['Cubicaje']
        if not np.isfinite(precio) or precio<=0 or not np.isfinite(cub) or cub<=0:
            raise ValueError(f'{nombre}: falta precio o cubicaje válido en à la carte.')
        semanal=float(r['Venta Semanal']);stock=float(r['Stock']);minima=float(r['Compra Mínima'])
        if not all(math.isfinite(v) for v in (stock,semanal,minima)) or semanal<0 or minima<=0:raise ValueError(f'{nombre}: falta equivalencia de bulto.')
        adicional=math.floor(((cobertura_max+reposicion)*semanal-stock)/minima+1e-8) if semanal>0 else 0
        maximo=max(original,adicional,0)
        if not maximo:continue
        b=bases.get(code,{})
        filas.append({'codigo':code,'Producto':nombre,'original':original,'stock':stock,'semanal':semanal,'minima':minima,
                      'precio':float(precio),'carta':float(cub),'bases':b.get('cubicaje',0),'familia':b.get('familia','Solo à la carte'),
                      'base':b.get('base',0),'maximo':maximo})
    df=pd.DataFrame(filas)
    if df.empty:raise ValueError('No hay productos elegibles para armar pallets.')
    if df.codigo.duplicated().any():raise ValueError('El pedido tiene códigos duplicados; revisar asociaciones antes de armar pallets.')
    return df,avisos


def buscar_alternativa(productos, limites, n_bases, n_carta, cobertura_min=1., reposicion=1., flete=0., tiempo=12.):
    """MILP: enteros por producto/pallet y bases completas por familia/pallet."""
    p=productos.reset_index(drop=True);n=len(p);k=n_bases+n_carta
    familias={r.familia:int(r.base) for r in p.itertuples() if r.base>0}
    fs=list(familias);q=n*k;offset=q;slack=q+n_bases*len(fs);add=slack+n;nv=add+n
    lb=np.zeros(nv);ub=np.full(nv,np.inf);c=np.zeros(nv);integer=np.zeros(nv)
    integer[:slack]=1
    rows=[];lower=[];upper=[]
    def constraint(d,lo=-np.inf,hi=np.inf):rows.append(d);lower.append(lo);upper.append(hi)
    for i,r in p.iterrows():
        limite=limites.get(r.codigo,[None,None]);indices=[j*n+i for j in range(k)]
        for j,idx in enumerate(indices):
            ub[idx]=r.maximo if j>=n_bases or r.base>0 else 0
        total={idx:1 for idx in indices}
        constraint(total,hi=r.maximo)
        # Piso de cobertura, solo hasta lo solicitado; los topes pueden limitarlo.
        requerido=max(0,math.ceil(((cobertura_min+reposicion)*r.semanal-r.stock)/r.minima-1e-8)) if r.semanal>0 else 0
        posible=sum((limite[t] if limite[t] is not None else r.maximo) for t,cuantos in [(0,n_bases),(1,n_carta)] if cuantos and (t or r.base>0))
        constraint(total,lo=min(requerido,r.original,posible))
        constraint({**total,slack+i:1},lo=r.original)
        constraint({**total,add+i:-1},hi=r.original)
        cobertura=r.stock/r.semanal if r.semanal>0 else 100.
        # Postergar productos menos cubiertos cuesta más; agregar paga su costo real.
        c[slack+i]=r.precio*(2+4/(1+max(0,cobertura)))/1000
        c[add+i]=r.precio/1000
        for t,cuantos in [(0,n_bases),(1,n_carta)]:
            if limite[t] is not None and cuantos:
                js=range(n_bases) if t==0 else range(n_bases,k)
                constraint({j*n+i:1 for j in js},hi=limite[t])
    for j in range(k):
        volume={j*n+i:round(float(p.iloc[i]['bases' if j<n_bases else 'carta'])*1000) for i in range(n)}
        constraint(volume,lo=90000,hi=100000)
        if j<n_bases:
            for fi,fam in enumerate(fs):
                idx=offset+j*len(fs)+fi
                d={j*n+i:1 for i in range(n) if p.iloc[i].familia==fam};d[idx]=-familias[fam]
                constraint(d,lo=0,hi=0)
    matrix=lil_matrix((len(rows),nv))
    for ri,d in enumerate(rows):
        for ci,v in d.items():matrix[ri,ci]=v
    result=milp(c,integrality=integer,bounds=Bounds(lb,ub),constraints=LinearConstraint(matrix.tocsr(),lower,upper),options={'time_limit':tiempo,'mip_rel_gap':0.001})
    if result.x is None:return None
    # Verificación independiente de restricciones antes de presentar una solución.
    x=result.x.copy();x[:slack]=np.rint(x[:slack]);ax=matrix.tocsr()@x
    if np.any(ax<np.array(lower)-1e-4) or np.any(ax>np.array(upper)+1e-4):return None
    # A igualdad de penalización buscar más ocupación, sin sacrificar cobertura/costo.
    fill=np.zeros(nv)
    for j in range(k):
        for i in range(n):fill[j*n+i]=-round(float(p.iloc[i]['bases' if j<n_bases else 'carta'])*1000)
    second=milp(fill,integrality=integer,bounds=Bounds(lb,ub),constraints=[LinearConstraint(matrix.tocsr(),lower,upper),LinearConstraint(c.reshape(1,-1),-np.inf,float(c@x)+1e-5)],options={'time_limit':tiempo,'mip_rel_gap':0.001})
    if second.x is not None:
        candidate=second.x.copy();candidate[:slack]=np.rint(candidate[:slack]);v=matrix.tocsr()@candidate
        if np.all(v>=np.array(lower)-1e-4) and np.all(v<=np.array(upper)+1e-4) and c@candidate<=c@x+1e-4:x=candidate
    cantidades=x[:q].reshape(k,n).astype(int);totales=cantidades.sum(axis=0)
    detalle=[];resumen=[]
    for j in range(k):
        modo='Por bases' if j<n_bases else 'À la carte';ocup=0
        for i in range(n):
            qty=int(cantidades[j,i]);r=p.iloc[i]
            if not qty:continue
            porcentaje=qty*r['bases' if j<n_bases else 'carta'];ocup+=porcentaje
            detalle.append({'Pallet':j+1,'Modalidad':modo,'Familia':r.familia,'Código Compra':r.codigo,'Producto':r.Producto,'Bultos':qty,'Ocupación (%)':porcentaje,'Costo referencia':qty*r.precio})
        if ocup > 100 + 1e-7 or ocup < 90 - 1e-7:return None
        resumen.append({'Pallet':j+1,'Modalidad':modo,'Bultos':int(cantidades[j].sum()),'Ocupación (%)':round(ocup,3),'Espacio libre (%)':round(100-ocup,3)})
    cambios=p[['codigo','Producto','familia','original']].rename(columns={'codigo':'Código Compra','familia':'Familia','original':'Pedido original'}).copy()
    cambios['Propuesta']=totales;cambios['Diferencia']=totales-p.original
    cambios['Cobertura estimada al recibir (semanas)']=[max(0,(r.stock+totales[i]*r.minima)/r.semanal-reposicion) if r.semanal>0 else np.nan for i,r in p.iterrows()]
    cambios['Costo referencia']=totales*p.precio
    resumen=pd.DataFrame(resumen)
    return {'bases':n_bases,'carta':n_carta,'resumen':resumen,'detalle':pd.DataFrame(detalle),'cambios':cambios,
            'agregados':int(np.maximum(totales-p.original,0).sum()),'postergados':int(np.maximum(p.original-totales,0).sum()),
            'costo':float((totales*p.precio).sum()),'flete':k*flete,'puntaje':float(c@x)+k*flete/1000,
            'busqueda_completa':result.status==0 and second.status==0,
            'carta_por_completar':bool(((resumen.Modalidad=='À la carte') & (resumen['Ocupación (%)']<99.9)).any())}
