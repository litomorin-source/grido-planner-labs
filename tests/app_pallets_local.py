"""Harness local: uploads simulados y guardados solo en memoria."""
from pathlib import Path
import os,hashlib
import pandas as pd
import streamlit as st
from ui.pallets import render_pallets
root=Path(__file__).resolve().parents[1]
datos=Path(os.environ['PALLETS_DATOS_PRUEBA'])
class Upload:
    def __init__(self,path):self.path=path
    def getvalue(self):return self.path.read_bytes()
class GH:
    def download_file_bytes(self,path):
        b=st.session_state.get('_master',(root/'data/Maestro_Productos_Grido.xlsx').read_bytes())
        return {'ok':True,'sha':hashlib.sha256(b).hexdigest(),'content_bytes':b}
    def upload_bytes_file(self,**kw):
        assert kw['expected_sha']==self.download_file_bytes('')['sha']
        st.session_state['_master']=kw['content_bytes'];return {'ok':True}
st.file_uploader=lambda label,**kw:Upload(datos/('Modelo de Carrito - 101665 carta.xlsx' if kw['key']=='pallets_carta' else 'Modelo de Carrito - 101665 (32).xlsx'))
import tempfile
with tempfile.TemporaryDirectory() as td:
    master=Path(td)/'master.xlsx';master.write_bytes(GH().download_file_bytes('')['content_bytes'])
    p=pd.read_excel(datos/'Pedido_Final (45).xlsx',sheet_name='Pedido Final')
    # El ensayo excluye Delicia igual que la decisión ya confirmada por el usuario.
    p=p[p['Código Compra']!=4000593]
    render_pallets(GH(),master,{'result':{'pedido':p},'semanas_reposicion_capacidad':1},[])
