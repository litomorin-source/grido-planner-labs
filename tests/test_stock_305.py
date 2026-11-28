from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from openpyxl import load_workbook
import motor
from unittest.mock import patch
from core.catalogo import resolver
ROOT=Path(__file__).resolve().parents[1]

class StockSeparadoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.folder=Path(self.tmp.name)
        self.master=self.folder/'master.xlsx'; self.master.write_bytes((ROOT/'data/Maestro_Productos_Grido.xlsx').read_bytes())
        self.stock=self.folder/'stock.csv'
        self.output=self.folder/'salida.xlsx'
        self.write_stock(-36,48)
    def tearDown(self): self.tmp.cleanup()
    def write_stock(self,fisico,transito):
        pd.DataFrame([{'Rubro':'Heladería','SubRubro':'Impulsivos','Grupo':'Bombones','Item':'Bombon Crocante x Unidad','Stock':str(fisico),'Tránsito':str(transito),'Bultos':'9999'}]).to_csv(self.stock,sep=';',index=False)
    def run_report(self):
        if getattr(self, 'sin_peso_carrito', False):
            refs=resolver(ROOT/'data/Modelo_de_Carrito.xlsx')
            refs['4000145']['peso']=None
            with patch('core.catalogo.resolver',return_value=refs):
                return motor.procesar_costo_stock(self.stock,self.master,self.output,ROOT/'data/Modelo_de_Carrito.xlsx')
        return motor.procesar_costo_stock(self.stock,self.master,self.output,ROOT/'data/Modelo_de_Carrito.xlsx')
    def remove_value(self,column):
        if column=='Peso Compra (kg)': self.sin_peso_carrito=True
        w=load_workbook(self.master);s=w['Productos'];cols={c.value:c.column for c in s[1]}
        for row in range(2,s.max_row+1):
            if motor.normalize(s.cell(row,cols['Producto Base']).value)=='bombon crocante':
                s.cell(row,cols[column]).value=None
        w.save(self.master)
    def test_separacion_precision_peso_y_excel(self):
        r=self.run_report();t=r['resumen_existencias'].set_index('Concepto')
        peso=3.31
        self.assertEqual(r['detalle'].iloc[0]['Origen peso'], 'Carrito Actual')
        self.assertAlmostEqual(t.loc['Stock físico','Bultos'],-.75)
        self.assertAlmostEqual(t.loc['En tránsito','Bultos'],1)
        self.assertAlmostEqual(t.loc['Total físico + tránsito','Bultos'],.25)
        self.assertAlmostEqual(t.loc['Stock físico','Kilos'],-.75*peso)
        self.assertAlmostEqual(t.loc['Total físico + tránsito','Kilos'],.25*peso)
        self.assertTrue(r['pendientes_medidas'].empty)
        w=load_workbook(self.output);s=w['Stock y tránsito']
        self.assertEqual(s['B2'].value,-.75)
        self.assertEqual(s['B2'].number_format,'#,##0')
        self.assertEqual(s['C2'].number_format,'#,##0.00')
        self.assertIn('Kilos tránsito',[c.value for c in w['Valorización producto'][1]])
        self.assertFalse(any('Pedido' in str(c.value) for c in s[1]))
    def test_sin_peso_no_inventa_kilos_y_mantiene_bultos(self):
        self.remove_value('Peso Compra (kg)');r=self.run_report()
        self.assertEqual(len(r['pendientes_medidas']),1)
        self.assertTrue(r['detalle']['Kilos físico'].isna().all())
        self.assertEqual(r['resumen_existencias'].iloc[0]['Productos sin kilos'],1)
        self.assertEqual(r['resumen_existencias'].iloc[0]['Bultos'],-.75)
    def test_sin_minima_no_supone_un_bulto(self):
        self.remove_value('Compra Mínima');r=self.run_report()
        self.assertEqual(r['resumen_existencias'].iloc[0]['Productos sin equivalencia'],1)
        self.assertTrue(r['detalle']['Bultos físico'].isna().all())
    def test_compensacion_no_oculta_peso_pendiente(self):
        self.write_stock(-48,48);self.remove_value('Peso Compra (kg)');r=self.run_report()
        self.assertEqual(r['detalle'].iloc[0]['Stock'],0)
        self.assertEqual(len(r['pendientes_medidas']),1)
    def test_cero_sin_peso_no_genera_pendiente(self):
        self.write_stock(0,0);self.remove_value('Peso Compra (kg)');r=self.run_report()
        self.assertTrue(r['pendientes_medidas'].empty)
        self.assertEqual(r['resumen_existencias']['Kilos'].sum(),0)

    def test_peso_historico_y_presentacion_pendiente(self):
        refs=resolver(ROOT/'data/Modelo_de_Carrito.xlsx')
        refs['4000145']['fuentes']['peso']='Histórico'
        refs['4000145']['fecha_peso']='2026-10-01'
        with patch('core.catalogo.resolver',return_value=refs):
            r=self.run_report()
            self.assertEqual(r['detalle'].iloc[0]['Origen peso'],'Carrito Histórico')
            self.assertAlmostEqual(r['resumen_existencias'].iloc[1]['Kilos'],3.31)
        refs['4000145']['revisar']=True
        with patch('core.catalogo.resolver',return_value=refs):
            r=self.run_report()
            self.assertEqual(len(r['pendientes_medidas']),1)
            self.assertEqual(r['resumen_existencias'].iloc[1]['Estado'],'Subtotal conocido')
