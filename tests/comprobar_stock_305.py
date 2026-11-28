from pathlib import Path
from io import BytesIO
import hashlib, os
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
app=AppTest.from_file(str(Path(__file__).with_name('app_interfaz_local.py')),default_timeout=50).run()
assert not app.exception
nombre='Stock_20261116_124624.csv'
contenido=(Path(os.environ['GRIDO_DATOS_PRUEBA'])/nombre).read_bytes()
app.session_state['archivos_operativos_260']={'stock':dict(bytes=contenido,nombre=nombre,hash=hashlib.sha256(contenido).hexdigest(),descripcion='Prueba')}
app.session_state['_permitir_guardado_prueba']=True
app.run()
app.radio(key='navegacion_labs').set_value('Stock y cámara').run()
next(b for b in app.button if b.label=='GENERAR INFORME COSTO STOCK').click().run()
assert not app.exception,[e.message for e in app.exception]
assert not list(app.error),[e.value for e in app.error]
w=load_workbook(BytesIO(app.session_state['informe_stock_bytes_260']))
s=w['Stock y tránsito']
assert s['A2'].value=='Stock físico'
assert s['A3'].value=='En tránsito'
assert s['B3'].value>0 and s['C3'].value>0
assert abs(s['B4'].value-s['B2'].value-s['B3'].value)<1e-8
assert abs(s['C4'].value-s['C2'].value-s['C3'].value)<1e-8
assert 'pedido_descargas_labs' not in app.session_state
print('OK: stock y tránsito con solo CSV de stock, pantalla, totales Excel y sin pedido generado.')
