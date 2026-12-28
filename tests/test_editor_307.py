"""Editor guiado: datos sintéticos, conversiones reales y guardados en memoria."""
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from openpyxl import Workbook, load_workbook
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import motor
from core.alta_productos import preparar_producto


def archivos(carpeta):
    wb = Workbook(); ws = wb.active; ws.title = 'Productos'
    ws.append(['Producto Base', 'Código Compra', 'Producto Compra', 'Compra Mínima',
               'Tipo Producto', 'Peso Compra (kg)', 'Unidades por presentación base', 'Activo', 'Excluir'])
    for row in [('frambuesas', '6003543', 'FRAMBUESAS 24 U X 120 G', 24, 'Producto cerrado', 2.88, 1),
                ('palitos', '1002', 'PALITOS 6 CAJAS X10', 6, 'Palito', 6, 10),
                ('mandarina', '1003', 'MANDARINA 7,800 KG', 1, 'Sabor 7,800 kg', 7.8, 1),
                ('pizza', '1004', 'PIZZA', 8, 'Producto cerrado', 4, 1),
                ('crocante', '1005', 'CROCANTE', 6, 'Fraccionable', 4.8, 8)]:
        ws.append(list(row) + ['Sí', 'No'])
    a=wb.create_sheet('Aliases')
    a.append(['Alias Detectado','Producto Base','Tipo Presentación','Pack Detectado','Regla Conversión','Origen','Grupo'])
    for name, base, tipo, pack in [('Frambuesas', 'frambuesas','Unidad', None),
                                 ('Palito individual','palitos','Unidad',None),
                                 ('Palito x10','palitos','Presentación base',None),
                                 ('Palito x20','palitos','Caja/pack',20),
                                 ('Mandarina','mandarina','Presentación base',None)]:
        a.append([name,base,tipo,pack,'','Stock','Helado'])
    wb.create_sheet('Exclusiones').append(['Producto'])
    c=wb.create_sheet('Configuración');c.append(['Parámetro','Valor'])
    c.append(['Semanas objetivo',4]);c.append(['Días analizados',14])
    wb.create_sheet('No tocar').append(['Historial intacto',123])
    maestro=carpeta/'maestro.xlsx';wb.save(maestro)
    cart=Workbook();cart.active.append(['Codigo','Descripcion','precio','Peso','Cubicaje'])
    for r in list(ws.values)[1:]:
        cart.active.append([r[1],r[2],1000,r[5],0.1])
    carrito=carpeta/'carrito.xlsx';cart.save(carrito)
    (carpeta/'stock.csv').write_text('stock sintético')
    return maestro, carrito


class Editor307(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.dir=Path(self.temp.name);self.maestro,self.carrito=archivos(self.dir)

    def test_tres_presentaciones_se_suman_y_se_preservan_hojas(self):
        nombres=['Palito individual','Palito x10','Palito x20']
        contenido={'Palito individual':('Unidad',None),'Palito x10':('Caja/pack',10),'Palito x20':('Caja/pack',20)}
        data,_=preparar_producto(self.maestro.read_bytes(),self.carrito,'palitos','1002',6,'Palito',6,
                                nombres,contenido,unidades_base=10)
        productos=motor.load_productos(BytesIO(data)).set_index('Producto Base').to_dict('index')
        alias=motor.load_aliases(BytesIO(data)).set_index('Alias Detectado')
        total=0
        for nombre, qty in zip(nombres,[10,1,2]):
            a=alias.loc[nombre]
            total+=motor.convert_quantity(nombre,'palitos',qty,a['Tipo Presentación'],a['Pack Detectado'],productos)[0]
        self.assertEqual(total / 6, 1)  # 10 + 10 + 40 = 60 unidades = 1 bulto
        self.assertEqual(list(load_workbook(BytesIO(data))['No tocar'].values),[('Historial intacto',123)])

    def test_alias_incompleto_o_fraccionario_impide_guardado(self):
        for n in [0,-1,1.5,float('nan')]:
            with self.subTest(n=n), self.assertRaises(ValueError):
                preparar_producto(self.maestro.read_bytes(),self.carrito,'palitos','1002',6,'Palito',6,
                                  ['Palito x10'],{'Palito x10':('Caja/pack',n)},unidades_base=10)

    def app(self, base, nombres):
        from streamlit.testing.v1 import AppTest
        source=f'''
from pathlib import Path
from unittest.mock import patch
import streamlit as st
import motor
from ui.productos import render_completar_productos
from core.alta_productos import MAESTRO, CARRITO
root=Path({str(self.dir)!r})
m=root/'maestro.xlsx';c=root/'carrito.xlsx'
p=motor.load_productos(m).set_index('Producto Base').loc[{base!r}]
pendiente=dict(producto={base!r},codigo=p['Código Compra'],motivo='Prueba',nombres={nombres!r},grupo='Helado',minima=p['Compra Mínima'],tipo=p['Tipo Producto'],unidades_base=p['Unidades por presentación base'])
class GitHubMemoria:
    def download_file_bytes(self,path):
        return dict(ok=True,content_bytes=(m if path==MAESTRO else c).read_bytes(),sha='version-prueba')
    def upload_bytes_file(self,**kwargs):
        st.session_state['guardado']=kwargs['content_bytes']
        return dict(ok=True)
with patch('ui.productos.pendientes_stock', return_value=[pendiente]):
    render_completar_productos(GitHubMemoria(),root/'stock.csv',m,c,'pin-prueba')
'''
        app=AppTest.from_string(source,default_timeout=30).run()
        app.selectbox[0].select(base).run()
        next(s for s in app.selectbox if s.label=='Artículo del Carrito').select_index(0).run()
        self.assertFalse(app.exception,[e.message for e in app.exception])
        return app

    def guardar(self, app):
        next(t for t in app.text_input if t.label=='PIN de administrador para guardar').set_value('pin-prueba').run()
        next(b for b in app.button if b.label=='Guardar producto en el Maestro').click().run()
        self.assertFalse(app.exception,[e.message for e in app.exception])
        return app.session_state['guardado']

    def test_ui_entero_y_guardado(self):
        app=self.app('frambuesas',['Frambuesas'])
        self.assertFalse(any('cada envase' in n.label for n in app.number_input))
        data=self.guardar(app)
        p=motor.load_productos(BytesIO(data)).set_index('Producto Base').loc['frambuesas']
        self.assertEqual(p['Compra Mínima'],24);self.assertEqual(p['Unidades por presentación base'],1)

    def test_ui_alias_ausentes_en_stock_y_correccion_persistida(self):
        app=self.app('palitos',['Palito individual'])
        cantidades=[n for n in app.number_input if n.label.startswith('Una cantidad')]
        self.assertEqual([n.value for n in cantidades],[1,10,20])
        cantidades[2].set_value(12).run()
        data=self.guardar(app)
        alias=motor.load_aliases(BytesIO(data)).set_index('Alias Detectado')
        self.assertEqual(alias.loc['Palito x20','Pack Detectado'],12)
        self.maestro.write_bytes(data)
        app=self.app('palitos',['Palito individual'])
        self.assertEqual([n.value for n in app.number_input if n.label.startswith('Una cantidad')],[1,10,12])

    def test_ui_nombre_nuevo_requiere_confirmar_contenido(self):
        app=self.app('palitos',['Palito nuevo x30'])
        cantidades=[n for n in app.number_input if n.label.startswith('Una cantidad')]
        self.assertEqual([n.value for n in cantidades],[1,0,10,20])
        self.assertFalse(app.button)
        cantidades[1].set_value(30).run()
        data=self.guardar(app)
        alias=motor.load_aliases(BytesIO(data)).set_index('Alias Detectado')
        self.assertEqual(alias.loc['Palito nuevo x30','Pack Detectado'],30)

    def test_ui_granel_y_datos_incompletos(self):
        app=self.app('mandarina',['Mandarina'])
        self.assertEqual(next(n.value for n in app.number_input if 'kilos contiene' in n.label),7.8)
        next(n for n in app.number_input if n.label.startswith('Una cantidad')).set_value(0).run()
        self.assertFalse(app.button)
        next(n for n in app.number_input if n.label.startswith('Una cantidad')).set_value(1).run()
        data=self.guardar(app)
        p=motor.load_productos(BytesIO(data)).set_index('Producto Base').loc['mandarina']
        self.assertEqual(p['Peso Compra (kg)'],7.8)


if __name__=='__main__':
    unittest.main()
