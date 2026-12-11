import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree
from analisis import RADIO_TIERRA

CATEGORIAS={1:'P1 — Crítica',2:'P2 — Alta',3:'P3 — Media',4:'P4 — Baja'}
COLORES={1:'#b91c1c',2:'#ea580c',3:'#d97706',4:'#64748b'}

def leer_arboles(origen):
    a=pd.read_csv(origen,sep=';',encoding='utf-8-sig')
    campos=['urgencia','lat','lng','barrio','vecinos_que_reportan','sobre_cables','corta_el_paso','ocupa_un_carril','en_la_vereda','ultimo_reporte']
    if faltan:=set(campos)-set(a): raise ValueError(f'Faltan columnas: {sorted(faltan)}')
    a=a[campos].copy()
    for c in campos[4:9]+['lat','lng']: a[c]=pd.to_numeric(a[c],errors='coerce')
    a=a[a.lat.between(-90,90)&a.lng.between(-180,180)].copy()
    a['barrio_identificado']=a.barrio.notna()&a.barrio.fillna('').str.strip().ne('')
    a['barrio']=a.barrio.where(a.barrio_identificado,'Sin barrio identificado')
    a['ultimo_reporte']=pd.to_datetime(a.ultimo_reporte,errors='coerce')
    a=a.sort_values('ultimo_reporte',na_position='first').drop_duplicates(['lat','lng'],keep='last').reset_index(drop=True)
    u=a.urgencia.fillna('').str.strip().str.lower()
    a['nivel']=np.select([a.sobre_cables.gt(0)|u.eq('sobre cables'),a.corta_el_paso.gt(0)|u.eq('corta todo el paso'),a.ocupa_un_carril.gt(0)|u.eq('ocupa un carril'),a.en_la_vereda.gt(0)|u.eq('en la vereda')],[1,2,3,4],default=5)
    a['prioridad']=a.nivel.map(CATEGORIAS).fillna('Por verificar')
    return a

def priorizar(a,luz=None,radio=500):
    a=a.copy(); a['sin_luz_cerca']=np.nan; a['horas_mediana_cerca']=np.nan; a['reportes_luz_cerca']=np.nan
    if luz is not None:
        a['sin_luz_cerca']=0; a['reportes_luz_cerca']=0
        if len(luz) and len(a):
            tree=BallTree(np.radians(luz[['lat','lng']].to_numpy()),metric='haversine')
            vecinos=tree.query_radius(np.radians(a[['lat','lng']].to_numpy()),r=radio/RADIO_TIERRA)
            for i,idx in zip(a.index,vecinos):
                g=luz.iloc[idx]; no=g[g.luz.eq('no')]; a.loc[i,['sin_luz_cerca','reportes_luz_cerca','horas_mediana_cerca']]=[len(no),len(g),no.horas_sin_luz.median() if len(no) else np.nan]
        # Outside identified neighborhoods the electricity dataset has unverified coverage.
        # Zero nearby observations is not evidence of electricity service.
        a.loc[a.reportes_luz_cerca.eq(0),'sin_luz_cerca']=np.nan
    a=a.sort_values(['nivel','sin_luz_cerca','horas_mediana_cerca','vecinos_que_reportan','ultimo_reporte','lat','lng'],ascending=[True,False,False,False,False,True,True],na_position='last').reset_index(drop=True)
    a.insert(0,'ranking',np.arange(1,len(a)+1)); return a
