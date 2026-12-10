import os, sys, time, re
import osmium
import requests
URL=os.environ['SUPABASE_URL'].rstrip('/')+'/rest/v1/places'
KEY=os.environ['SUPABASE_SERVICE_ROLE_KEY']
session = requests.Session()
session.headers.update({
    'apikey': KEY,
    'Prefer': 'resolution=merge-duplicates,return=minimal'
})

if not KEY.startswith('sb_secret_'):
    session.headers['Authorization'] = 'Bearer ' + KEY
class Importer(osmium.SimpleHandler):
    def __init__(self):
        super().__init__(); self.batch=[]; self.count=0
    def flush(self):
        if not self.batch:return
        for attempt in range(5):
            try:
                r=session.post(URL,params={'on_conflict':'osm_id'},json=self.batch,timeout=90)
                if r.status_code not in (429,500,502,503,504):
                    if not r.ok:
                        print(r.status_code, r.text, flush=True)
                    r.raise_for_status()
                    break
            except (requests.Timeout,requests.ConnectionError):
                pass
            time.sleep(2**attempt)
        else: raise RuntimeError('Importazione interrotta: errore temporaneo API')
        self.count+=len(self.batch); self.batch=[]
        if self.count%5000==0:print(self.count,flush=True)
    def add(self,obj,typ,lat,lon):
        t=obj.tags
        category=next((c for k,v,c in [('leisure','playground','Parchi giochi'),('amenity','library','Biblioteche'),('amenity','restaurant','Ristoranti'),('tourism','museum','Musei'),('leisure','park','Parchi'),('leisure','indoor_play','Ludoteche'),('tourism','zoo','Zoo')] if t.get(k)==v),None)
        subtype=None
        if t.get('amenity')=='hospital' or t.get('healthcare')=='hospital':
            category,subtype='Salute','Ospedale'
        if t.get('amenity')=='pharmacy' or t.get('healthcare')=='pharmacy':
            category,subtype='Salute','Farmacia'
        name=(t.get('name') or '').lower()
        if t.get('emergency')=='emergency_ward' or t.get('healthcare')=='emergency_ward' or (category=='Salute' and subtype=='Ospedale' and t.get('emergency')=='yes') or (re.search(r'\bpronto soccorso\b',name) and (t.get('healthcare') or t.get('amenity') in ('hospital','clinic','doctors'))):
            category,subtype='Salute','Pronto soccorso'
        if t.get('healthcare')=='out_of_hours' or t.get('healthcare:speciality')=='out_of_hours' or t.get('emergency')=='out_of_hours' or (re.search(r'\b(guardia medica|continuità assistenziale|continuita assistenziale)\b',name) and (t.get('healthcare') or t.get('amenity') in ('clinic','doctors','hospital'))):
            category,subtype='Salute','Continuità assistenziale'
        if t.get('leisure')=='water_park':
            category,subtype='Piscine e acquapark','Acquapark'
        elif t.get('leisure')=='swimming_pool' or (t.get('leisure')=='sports_centre' and 'swimming' in (t.get('sport') or '').split(';')):
            if t.get('access') in ('yes','public','permissive') or (t.get('leisure')=='sports_centre' and t.get('access') not in ('private','no')):
                category,subtype='Piscine e acquapark','Piscina'
        changing=t.get('changing_table')=='yes'
        if not category and changing:category='Fasciatoi'
        if not category or not (35<=lat<=48 and 6<=lon<=19):return
        services={k:True for k in ('changing_table','highchair','wheelchair') if t.get(k)=='yes'}
        if subtype:
            services['subtype']=subtype
            if subtype=='Piscina': services['pool_eligible']=True
            if subtype=='Pronto soccorso' and (t.get('amenity')=='hospital' or t.get('healthcare')=='hospital'): services['hospital']=True
            for k in ('opening_hours','phone','contact:phone','website','contact:website','access'):
                if t.get(k): services[k]=t.get(k)
            for k in ('indoor','outdoor','fee','emergency'):
                if t.get(k) in ('yes','no'): services[k]=t.get(k)=='yes'
        self.batch.append(dict(osm_id=f'{typ}{obj.orig_id() if typ != "node" else obj.id}',name=t.get('name') or category,category=category,lat=lat,lon=lon,services=services,source='OpenStreetMap',published=True))
        if len(self.batch)>=500:self.flush()
    def node(self,n):
        if n.location.valid():self.add(n,'node',n.location.lat,n.location.lon)
    def area(self,a):
        try:
            import json
            from shapely.geometry import shape
            p=shape(json.loads(osmium.geom.GeoJSONFactory().create_multipolygon(a))).representative_point()
        except (RuntimeError,ValueError):return
        # area IDs encode the original way/relation ID
        self.add(a,'way' if a.from_way() else 'relation',p.y,p.x)
        # use original OSM ID, not derived area ID
    
# area IDs must be converted before constructing the key
if __name__=='__main__':
    h=Importer(); h.apply_file(sys.argv[1],locations=True,idx='flex_mem'); h.flush(); print(f'Importati o aggiornati: {h.count}')
