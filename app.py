from pathlib import Path
import io
import html
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium
from branca.element import MacroElement, Template
from analisis import leer_csv, zonas
from arboles import leer_arboles, priorizar, CATEGORIAS

# Escala de prioridad compartida por ambos mapas.
PALETA_5 = {
    'critica': '#7f0000',
    'muy_alta': '#dc2626',
    'alta': '#f97316',
    'media': '#facc15',
    'baja': '#16a34a',
}
COLOR_DESCONOCIDO = '#64748b'

def color_prioridad_luz(score):
    if pd.isna(score):
        return COLOR_DESCONOCIDO
    if score >= 80:
        return PALETA_5['critica']
    if score >= 60:
        return PALETA_5['muy_alta']
    if score >= 40:
        return PALETA_5['alta']
    if score >= 20:
        return PALETA_5['media']
    return PALETA_5['baja']

def color_prioridad_arbol(nivel, sin_luz_cerca):
    # P1 conserva su prioridad incluso sin evidencia eléctrica cercana.
    if nivel == 1:
        return PALETA_5['critica'] if pd.notna(sin_luz_cerca) and sin_luz_cerca > 0 else PALETA_5['muy_alta']
    return {2: PALETA_5['alta'], 3: PALETA_5['media'],
            4: PALETA_5['baja']}.get(nivel, COLOR_DESCONOCIDO)

class AjustarVista(MacroElement):
    # Un mapa dentro de una pestaña oculta mide 0x0 px y fit_bounds lo deja en zoom 0
    # (el mundo entero). Este ajuste se repite cuando el mapa obtiene tamaño real.
    _template = Template('''
        {% macro script(this, kwargs) %}
        (function (mapa, limites) {
            // Se reencuadra en cada cambio de tamaño hasta que la persona mueve el mapa.
            var tocado = false;
            ['mousedown', 'wheel', 'touchstart', 'keydown'].forEach(function (ev) {
                mapa.getContainer().addEventListener(ev, function () { tocado = true; }, {passive: true});
            });
            function ajustar() {
                mapa.invalidateSize();
                var t = mapa.getSize();
                if (tocado || t.x === 0 || t.y === 0) return;
                mapa.fitBounds(limites, {maxZoom: {{ this.max_zoom }}, animate: false});
            }
            mapa.on('resize', ajustar);
            window.addEventListener('resize', ajustar);
            ajustar();
        })({{ this._parent.get_name() }}, {{ this.limites|tojson }});
        {% endmacro %}
    ''')

    def __init__(self, limites, max_zoom=15):
        super().__init__()
        self._name = 'AjustarVista'
        self.limites = limites
        self.max_zoom = max_zoom

def ajustar_vista(mapa, lat, lng):
    AjustarVista([[float(lat.min()), float(lng.min())], [float(lat.max()), float(lng.max())]]).add_to(mapa)

def leyenda_colores(etiquetas):
    items = ''.join(
        f'<span style="display:inline-flex;align-items:center;gap:6px;margin:4px 14px 4px 0">'
        f'<span style="width:13px;height:13px;border-radius:50%;background:{color};border:1px solid #777"></span>'
        f'{html.escape(texto)}</span>' for color, texto in etiquetas
    )
    st.markdown(items, unsafe_allow_html=True)

st.set_page_config(page_title='Monitor de emergencias urbanas',layout='wide')
st.title('Monitor de emergencias urbanas | Asunción')

@st.cache_data
def procesar(contenido,radio,pesos):
    d=leer_csv(io.BytesIO(contenido))
    return d,zonas(d,radio,pesos)

@st.cache_data
def procesar_arboles(contenido,luz,radio):
    return priorizar(leer_arboles(io.BytesIO(contenido)),luz,radio)

def fuente(carpeta,archivo,patron):
    if archivo is not None: return archivo.getvalue(),archivo.name
    archivos=list(Path(carpeta).expanduser().glob(patron))
    if not archivos: return None,None
    ultimo=max(archivos,key=lambda p:p.stat().st_mtime)
    return ultimo.read_bytes(),ultimo.name

def vista_luz(d,z,nombre,radio):
    st.caption(f'Archivo: {nombre} | Último reporte válido: {d.fecha_hora.max()}')
    a,b,c,e=st.columns(4)
    a.metric('Reportes depurados',f'{len(d):,}'); b.metric('Sin luz',f'{d.luz.eq("no").sum():,}'); c.metric('% sin luz',f'{100*d.luz.eq("no").mean():.1f}%'); e.metric('Zonas',len(z))
    if z.empty: st.success('No hay reportes sin luz en la base procesada.'); return
    modo=st.radio('Ranking', ['Concentración','Gravedad'],horizontal=True)
    rank='ranking_concentracion' if modo=='Concentración' else 'ranking_gravedad'
    barrios=st.multiselect('Filtrar barrios (vacío = todos)',sorted(z.barrio.unique()))
    col1,col2,col3=st.columns(3)
    minimo=col1.number_input('Mínimo de reportes sin luz',min_value=1,value=1,step=1)
    limite=col2.number_input('Cantidad máxima de zonas visibles',min_value=1,max_value=len(z),value=len(z),step=1)
    verificar=col3.checkbox('Solo zonas para verificar')
    f=z[z.sin_luz.ge(minimo)]
    if barrios: f=f[f.barrio.isin(barrios)]
    if verificar: f=f[f.verificar.ne('')]
    f=f.sort_values(rank).head(limite)
    st.caption(f'{len(f)} zonas visibles · {f.sin_luz.sum()} reportes sin luz asignados. Los rankings son globales.')
    mapa=folium.Map(location=[-25.29,-57.60],zoom_start=12,tiles='OpenStreetMap')
    for r in f.itertuples():
        score=r.indice_gravedad if modo=='Gravedad' else 100*r.sin_luz/z.sin_luz.max()
        color=color_prioridad_luz(score)
        h='N/D' if pd.isna(r.horas_mediana) else f'{r.horas_mediana:.1f} h'
        titulo=f'#{getattr(r,rank)} · {html.escape(r.barrio)}'
        detalle=f'<b>{titulo}</b><br>{r.zona_id}<br>Sin luz: {r.sin_luz}/{r.reportes_total} ({r.pct_sin_luz:.1f}%)<br>Mediana: {h}<br>Gravedad: {r.indice_gravedad:.1f}<br>{html.escape(r.verificar)}'
        folium.Circle([r.latitud,r.longitud],radius=radio,color=color,weight=1,fill=True,fill_color=color,fill_opacity=.12,tooltip=titulo,popup=folium.Popup(detalle,max_width=300)).add_to(mapa)
        folium.CircleMarker([r.latitud,r.longitud],radius=5,color=color,fill=True,fill_color=color,fill_opacity=.9,tooltip=detalle).add_to(mapa)
    if len(f): ajustar_vista(mapa,f.latitud,f.longitud)
    st_folium(mapa,height=570,use_container_width=True,returned_objects=[],key='mapa_luz')
    leyenda_colores([(PALETA_5['critica'], 'Crítica: 80–100'), (PALETA_5['muy_alta'], 'Muy alta: 60–<80'), (PALETA_5['alta'], 'Alta: 40–<60'), (PALETA_5['media'], 'Media: 20–<40'), (PALETA_5['baja'], 'Baja: 0–<20')])
    st.caption('Puntaje de gravedad o concentración relativa, según el ranking. Verde indica menor prioridad relativa, no suministro restablecido.')
    cols=[rank,'zona_id','barrio','latitud','longitud','sin_luz','reportes_total','pct_sin_luz','horas_mediana','indice_gravedad','horas_sin_dato','verificar']
    st.dataframe(f[cols],hide_index=True,use_container_width=True)
    for campo,label in [('ranking_concentracion','Concentración'),('ranking_gravedad','Gravedad')]:
        st.download_button(f'Descargar ranking completo: {label}',z.sort_values(campo).to_csv(index=False,encoding='utf-8-sig').encode('utf-8-sig'),file_name=f'ranking_{campo}.csv',mime='text/csv')
    st.caption('Los círculos pueden superponerse, pero cada reporte sin luz se asigna una sola vez. Los porcentajes se refieren a reportes asignados, no a hogares. Horas desconocidas aportan cero al índice y se señalan para verificar. Los datos no prueban la causa del corte.')

def vista_arboles(a,nombre,radio):
    st.caption(f'Archivo: {nombre} | Último reporte: {a.ultimo_reporte.max()}')
    if a.empty:
        st.info('No hay ubicaciones válidas.'); return
    ambito=st.radio('Cobertura de árboles',['Todos los registros','Solo con barrio identificado','Sin barrio identificado'],horizontal=True)
    base=a.copy()
    if ambito=='Solo con barrio identificado': base=base[base.barrio_identificado]
    elif ambito=='Sin barrio identificado': base=base[~base.barrio_identificado]
    cols=st.columns(5)
    cols[0].metric('Ubicaciones',len(base))
    for i,c in CATEGORIAS.items(): cols[i].metric(c,int(base.nivel.eq(i).sum()))
    st.bar_chart(base.prioridad.value_counts().reindex(list(CATEGORIAS.values())+['Por verificar'],fill_value=0))
    c1,c2,c3=st.columns(3)
    niveles=c1.multiselect('Prioridades',list(CATEGORIAS.values())+['Por verificar'],default=list(CATEGORIAS.values())+['Por verificar'])
    barrios=c2.multiselect('Barrios de árboles (vacío = todos)',sorted(base.barrio.unique()))
    limite=c3.number_input('Máximo de árboles visibles',min_value=1,value=max(1,len(base)),step=1)
    f=base[base.prioridad.isin(niveles)]
    if barrios: f=f[f.barrio.isin(barrios)]
    f=f.head(limite)
    st.caption(f'{len(f)} ubicaciones visibles · Ranking global · Radio eléctrico: {radio} m')
    mapa=folium.Map(location=[-25.29,-57.60],zoom_start=12,tiles='OpenStreetMap')
    for nivel in [4,3,2,1,5]:
        capa=folium.FeatureGroup(name=CATEGORIAS.get(nivel,'Por verificar'))
        for r in f[f.nivel.eq(nivel)].itertuples():
            n='N/D' if pd.isna(r.sin_luz_cerca) else str(int(r.sin_luz_cerca))
            h='N/D' if pd.isna(r.horas_mediana_cerca) else f'{r.horas_mediana_cerca:.1f} h'
            titulo=f'#{r.ranking} · {html.escape(r.barrio)} · {r.prioridad}'
            detalle=f'<b>{titulo}</b><br>Vecinos: {r.vecinos_que_reportan}<br>Sin luz cerca: {n}<br>Mediana: {h}<br><a href="https://www.google.com/maps?q={r.lat},{r.lng}" target="_blank" rel="noopener noreferrer">Abrir ubicación</a>'
            folium.CircleMarker([r.lat,r.lng],radius=7 if nivel==1 else 5,color=color_prioridad_arbol(nivel,r.sin_luz_cerca),fill=True,fill_color=color_prioridad_arbol(nivel,r.sin_luz_cerca),fill_opacity=.9,tooltip=titulo,popup=folium.Popup(detalle,max_width=320)).add_to(capa)
        capa.add_to(mapa)
    folium.LayerControl().add_to(mapa)
    # Encuadre inicial sobre los árboles con barrio de Asunción, como el mapa eléctrico;
    # los registros sin barrio (área metropolitana) siguen en el mapa al alejar el zoom.
    encuadre=f[f.barrio_identificado] if f.barrio_identificado.any() else f
    if len(encuadre): ajustar_vista(mapa,encuadre.lat,encuadre.lng)
    st_folium(mapa,height=570,use_container_width=True,returned_objects=[],key='mapa_arboles')
    leyenda_colores([(PALETA_5['critica'], 'P1: cables + reportes sin luz cercanos'), (PALETA_5['muy_alta'], 'P1: cables sin reportes sin luz cercanos confirmados'), (PALETA_5['alta'], 'P2: bloqueo total'), (PALETA_5['media'], 'P3: carril'), (PALETA_5['baja'], 'P4: vereda'), (COLOR_DESCONOCIDO, 'Por verificar')])
    st.caption('Los dos colores rojos corresponden a P1. No se confirma que el árbol cause el corte. N/D indica ausencia de información eléctrica cercana, no ausencia de corte.')
    columnas=['ranking','prioridad','barrio','lat','lng','sin_luz_cerca','horas_mediana_cerca','vecinos_que_reportan','sobre_cables','corta_el_paso','ocupa_un_carril','en_la_vereda','ultimo_reporte']
    tabla=f[columnas].copy(); tabla['mapa']=f.apply(lambda r:f'https://www.google.com/maps?q={r.lat},{r.lng}',axis=1) if len(f) else pd.Series(dtype=str)
    st.dataframe(tabla,hide_index=True,use_container_width=True,column_config={'mapa':st.column_config.LinkColumn('Ubicación',display_text='Abrir mapa')})
    st.download_button('Descargar ranking completo de árboles',a.to_csv(index=False).encode('utf-8-sig'),file_name='ranking_arboles.csv',mime='text/csv')
    st.warning('Los casos sobre cables requieren coordinación con ANDE. Un bloqueo de acceso de emergencia o riesgo para personas puede requerir prioridad inmediata tras verificación. El ranking es orientativo; no autoriza retirar árboles sobre cables.')
    st.caption('Los reportes eléctricos cercanos pueden contarse en varios árboles; no se deben sumar. Sin barrio identificado no implica necesariamente estar fuera de Asunción.')

with st.sidebar:
    st.header('Fuentes de datos')
    carpeta=st.text_input('Carpeta de descargas',str(Path.home()/'Downloads'))
    archivo_luz=st.file_uploader('CSV de electricidad',type=['csv'],key='archivo_luz')
    archivo_arbol=st.file_uploader('CSV de árboles caídos',type=['csv'],key='archivo_arbol')
    st.button('Buscar últimas descargas / actualizar')
    radio=st.select_slider('Radio de agrupación eléctrica (m)',options=[100,200,300,500,750,1000],value=500)
    radio_arbol=st.select_slider('Radio eléctrico alrededor del árbol (m)',options=[100,200,300,500,750,1000],value=500)
    st.subheader('Pesos de gravedad eléctrica')
    pesos=tuple(st.slider(k,0,100,v) for k,v in [('Cantidad',40),('Proporción',30),('Duración',30)])

d=z=None; nombre_luz=None; error_luz=None
try:
    contenido,nombre_luz=fuente(carpeta,archivo_luz,'semaforo-reportes-*.csv')
    if contenido is not None:
        if sum(pesos): d,z=procesar(contenido,radio,pesos)
        else: d=leer_csv(io.BytesIO(contenido)); error_luz='Al menos un peso debe ser positivo.'
except Exception as e: error_luz=f'No se pudo procesar electricidad: {e}'
t1,t2=st.tabs(['⚡ Cortes eléctricos','🌳 Árboles caídos'])
with t1:
    if error_luz: st.error(error_luz)
    elif d is None: st.info('Descargá o cargá un archivo semaforo-reportes-*.csv.')
    else: vista_luz(d,z,nombre_luz,radio)
with t2:
    try:
        contenido,nombre=fuente(carpeta,archivo_arbol,'arboles-caidos-*.csv')
        if contenido is None: st.info('Descargá o cargá un archivo arboles-caidos-*.csv.')
        else:
            if d is None: st.info('Sin base eléctrica: se prioriza por afectación y reportes vecinales.')
            else: st.caption(f'Cruce eléctrico: {nombre_luz} · último reporte: {d.fecha_hora.max()}')
            vista_arboles(procesar_arboles(contenido,d,radio_arbol),nombre,radio_arbol)
    except Exception as e: st.error(f'No se pudo procesar árboles: {e}')

