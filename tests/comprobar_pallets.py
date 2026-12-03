from pathlib import Path
from streamlit.testing.v1 import AppTest
app=AppTest.from_file(str(Path(__file__).with_name('app_pallets_local.py')),default_timeout=160).run()
def check():assert not app.exception,[e.message for e in app.exception]
check()
app.button(key='pallets_guardar_limites').click().run();check()
assert '_master' in app.session_state
app.button(key='pallets_buscar').click().run();check()
assert not list(app.error),[e.value for e in app.error]
resultados=app.session_state['pallets_resultados'];assert resultados
r=next(r for r in resultados if r['bases']==1 and r['carta']==1)
dubai=r['detalle'].query('`Código Compra`=="4000909"').groupby('Modalidad').Bultos.sum()
assert dubai.to_dict()=={'Por bases':3,'À la carte':3},dubai
assert all(90<=v<=100 for v in r['resumen']['Ocupación (%)'])
assert any('DESCARGAR PROPUESTA' in d.label for d in app.get('download_button'))
app.number_input(key='pallets_max_cobertura').set_value(4.5).run();check()
assert 'pallets_resultados' not in app.session_state
print('OK: búsqueda real, 3+3 Dubai, límites guardados, exportación, ocupación y resultados invalidados al cambiar criterios.')
for r in resultados:print(r['bases'],r['carta'],r['resumen']['Ocupación (%)'].tolist(),r['agregados'],r['postergados'],r['busqueda_completa'])
