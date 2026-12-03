from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import Mock
import pandas as pd
from openpyxl import load_workbook
from core.pallets import *

class PalletsTests(unittest.TestCase):
    def productos(self):
        return pd.DataFrame([dict(codigo=code,Producto=code,original=ori,stock=0,semanal=5,minima=1,precio=10,carta=10,bases=10,familia='Granel',base=5,maximo=30) for code,ori in [('1',10),('2',20)]])
    def revisar(self,r,p,nb):
        self.assertIsNotNone(r)
        self.assertTrue(r['resumen']['Ocupación (%)'].between(90,100).all())
        self.assertTrue((r['detalle'].Bultos%1==0).all())
        for pallet,df in r['detalle'].query('Modalidad=="Por bases"').groupby('Pallet'):
            self.assertEqual(df.Bultos.sum()%5,0)
    def test_tope_por_modalidad_no_por_pallet(self):
        p=self.productos()
        r=buscar_alternativa(p,{'1':[3,3]},2,0,cobertura_min=0,tiempo=2);self.revisar(r,p,2)
        self.assertLessEqual(r['detalle'].query('`Código Compra`=="1"').Bultos.sum(),3)
        r=buscar_alternativa(p,{'1':[3,3]},1,1,cobertura_min=0,tiempo=2);self.revisar(r,p,1)
        cantidades=r['detalle'].query('`Código Compra`=="1"').groupby('Modalidad').Bultos.sum()
        self.assertEqual(cantidades.to_dict(),{'Por bases':3,'À la carte':3})
    def test_inviable_no_inventa_solucion(self):
        p=self.productos();p['maximo']=1
        self.assertIsNone(buscar_alternativa(p,{},1,0,cobertura_min=0,tiempo=1))
    def test_limites_invalidos_y_cero(self):
        for value in [-1,1.2,'abc']:
            with self.assertRaises(ValueError):validar_limites(pd.DataFrame([['1',value,3]],columns=COLUMNAS_LIMITES))
        self.assertEqual(validar_limites(pd.DataFrame([['1',0,None]],columns=COLUMNAS_LIMITES)),{'1':[0,None]})
    def test_guardado_con_conflicto_y_sin_pisar_hojas(self):
        original=(Path(__file__).resolve().parents[1]/'data/Maestro_Productos_Grido.xlsx').read_bytes()
        gh=Mock();gh.download_file_bytes.return_value={'ok':True,'sha':'v1','content_bytes':original};gh.upload_bytes_file.return_value={'ok':True}
        tabla=pd.DataFrame([['4000909',3,3],['4000050',0,None]],columns=COLUMNAS_LIMITES)
        guardar_limites(gh,original,tabla)
        kwargs=gh.upload_bytes_file.call_args.kwargs
        self.assertEqual(kwargs['expected_sha'],'v1')
        a=load_workbook(BytesIO(original));b=load_workbook(BytesIO(kwargs['content_bytes']))
        for name in a.sheetnames:self.assertEqual(list(a[name].values),list(b[name].values))
        self.assertEqual(validar_limites(leer_limites(kwargs['content_bytes'])),{'4000909':[3,3],'4000050':[0,None]})
        gh.upload_bytes_file.reset_mock();gh.download_file_bytes.return_value['content_bytes']=b'diferente'
        with self.assertRaises(ValueError):guardar_limites(gh,original,tabla)
        gh.upload_bytes_file.assert_not_called()
    def test_cobertura_y_discontinuados(self):
        pedido=pd.DataFrame([{'Producto':n,'Código Compra':c,'Packs a Comprar':ori,'Stock':stock,'Venta Semanal':10,'Compra Mínima':1} for n,c,ori,stock in [('bajo',1,5,0),('sobrado',2,0,200),('discontinuado',3,5,0)]])
        carta=pd.DataFrame([{'codigo':str(i),'precio':1,'Cubicaje':1} for i in range(1,4)]).set_index('codigo')
        p,avisos=preparar_productos(pedido,carta,{}, {'discontinuado':'Discontinuado'},set(),5,1)
        self.assertEqual(p.codigo.tolist(),['1']);self.assertEqual(p.maximo.iloc[0],60)
