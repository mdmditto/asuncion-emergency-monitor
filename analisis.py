import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

RADIO_TIERRA = 6371008.8

def leer_csv(origen):
    d = pd.read_csv(origen, sep=';', dtype={'barrio_codigo':str,'reportante':str}, encoding='utf-8-sig')
    requeridas = {'fecha_hora','barrio_codigo','barrio','lat','lng','luz','horas_sin_luz','reportante'}
    if faltan := requeridas - set(d.columns):
        raise ValueError(f'Faltan columnas: {sorted(faltan)}')
    d = d[list(requeridas)].copy()
    d['fecha_hora'] = pd.to_datetime(d.fecha_hora, errors='coerce')
    for c in ['lat','lng','horas_sin_luz']:
        d[c] = pd.to_numeric(d[c], errors='coerce')
    d['luz'] = d.luz.str.strip().str.lower().replace({'sí':'si'})
    d = d[d.barrio_codigo.notna() & d.barrio.notna() & d.lat.between(-90,90) & d.lng.between(-180,180) & d.fecha_hora.notna() & d.luz.isin(['si','no'])]
    d = d.sort_values('fecha_hora', kind='stable')
    con_id = d.reportante.notna() & d.reportante.str.strip().ne('')
    d = pd.concat([d[con_id].drop_duplicates(['reportante','lat','lng'],keep='last'),d[~con_id]],ignore_index=True)
    d.loc[d.horas_sin_luz.lt(0),'horas_sin_luz'] = np.nan
    return d

def zonas(d, radio=500, pesos=(40,30,30), referencia=72):
    filas=[]
    for barrio,g in d.groupby('barrio',sort=True):
        g=g.sort_values(['lat','lng'],kind='stable').reset_index(drop=True)
        coords=np.radians(g[['lat','lng']].to_numpy())
        no=g.luz.eq('no').to_numpy()
        if not no.any(): continue
        vecinos=BallTree(coords,metric='haversine').query_radius(coords,r=radio/RADIO_TIERRA)
        libre=np.ones(len(g),dtype=bool)
        while (libre & no).any():
            candidatos=np.flatnonzero(libre & no)
            centro=max(candidatos,key=lambda i: np.count_nonzero(libre[vecinos[i]] & no[vecinos[i]]))
            idx=vecinos[centro][libre[vecinos[centro]]]
            libre[idx]=False
            afectados=g.iloc[idx][g.iloc[idx].luz.eq('no')]
            h=afectados.horas_sin_luz.dropna()
            filas.append(dict(barrio=barrio,latitud=g.at[centro,'lat'],longitud=g.at[centro,'lng'],radio_m=radio,reportes_total=len(idx),sin_luz=len(afectados),pct_sin_luz=100*len(afectados)/len(idx),horas_mediana=h.median(),horas_con_dato=len(h),horas_sin_dato=len(afectados)-len(h),cortes_60h=int(h.ge(60).sum())))
    if not filas: return pd.DataFrame()
    z=pd.DataFrame(filas)
    z.insert(0,'zona_id',[f'Z{i:03d}' for i in range(1,len(z)+1)])
    w=np.asarray(pesos,dtype=float); w=100*w/w.sum()
    z['indice_gravedad']=w[0]*z.sin_luz/z.sin_luz.max()+w[1]*z.pct_sin_luz/100+w[2]*(z.horas_mediana.fillna(0)/referencia).clip(0,1)
    z['verificar']=np.where(z.horas_con_dato.eq(0),'Duración desconocida',np.where(z.horas_mediana.ge(60)&z.sin_luz.lt(5),'Corte prolongado, pocos reportes',''))
    for campo,rank in [('sin_luz','ranking_concentracion'),('indice_gravedad','ranking_gravedad')]:
        orden=z.sort_values([campo,'zona_id'],ascending=[False,True]).index
        z.loc[orden,rank]=np.arange(1,len(z)+1)
        z[rank]=z[rank].astype(int)
    assert z.sin_luz.sum()==d.luz.eq('no').sum()
    return z
