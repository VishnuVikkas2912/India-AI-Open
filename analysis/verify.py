"""Independent pandas re-implementation of the 12 answers; fails if SQL and pandas disagree."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import pandas as pd, numpy as np
from run_pipeline import connect, questions, RAW
r=pd.read_csv(RAW/'orders.csv')
utc=r.created_at.str.endswith('Z')
r['ts']=pd.to_datetime(r.created_at.str.replace('Z','').str.replace('T',' '))+pd.to_timedelta(np.where(utc,330,0),unit='min')
dd=r.drop_duplicates('order_id'); c=dd[~dd.is_test]
ref=c[c.status=='REFUNDED']; ref=pd.Series(-ref.gmv.values,index=ref.order_id.str[:-2])
o=c[c.status=='DELIVERED'].copy(); o['ref']=o.order_id.map(ref).fillna(0)
o['night']=o.ts.dt.hour<4; p=o[o.ts>='2026-09-28'].copy()
city={'bombay':'Mumbai','mumbai':'Mumbai','bangalore':'Bengaluru','blr':'Bengaluru','bengaluru':'Bengaluru','gurgaon':'Gurugram','gurugram':'Gurugram','hyd':'Hyderabad','hyderabad':'Hyderabad'}
p['cty']=p.city.str.strip().str.lower().map(city)
rate=pd.read_csv(RAW/'cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
p['cm']=.22*(p.gmv-p.discount)+p.delivery_fee-p.ts.dt.hour.map(rate)-7
st=pd.read_csv(RAW/'stores.csv'); nights=(p.ts.max().normalize()-pd.Timestamp('2026-09-28')).days+1
fixed=st[st.night_enabled].groupby('city').size()*nights*2300
g=p.groupby('night'); e=pd.read_csv(RAW/'experiment_assignment.csv')
pc=p[p.night].groupby('cty').cm.agg(['sum','count']); pc_cm=(pc['sum']-fixed)/pc['count']
nc=p[p.night].groupby('customer_id').size()
pu=p[p.night].merge(e,on='customer_id').groupby('experiment_group').size()/e.groupby('experiment_group').size()
mine={1:len(o), 2:(p.gmv-p.ref).groupby(p.cty).sum().max(), 3:100*p.night.mean(), 4:g.gmv.mean()[True],
 5:100*(p.delivered_minutes<=p.promised_minutes)[p.night].mean(), 6:(p[p.night].cm.sum()-fixed.sum())/p.night.sum(),
 7:pc_cm.idxmin(), 8:100*(nc>=2).mean(), 9:100*p[p.night].ref.sum()/p[p.night].gmv.sum(), 10:len(r)-len(dd),
 11:int(utc.sum()), 12:100*(pu['free_delivery']/pu['control']-1)}
sql={}
for n,_,_,df in questions(connect()):
    col={1:'delivered_orders',2:'net_gmv',3:'night_share_pct',4:'aov',5:'on_time_pct',6:'cm_per_order',7:'city',8:'repeat_pct',9:'refund_rate_pct',10:'duplicate_rows',11:'utc_rows'}
    if n in (4,5,6,9): sql[n]=df.set_index('daypart')[col[n]]['night']
    elif n==12: sql[n]=df.set_index('g').lift_pct['free_delivery']
    else: sql[n]=df[col[n]].iloc[0]
bad=[n for n in mine if not (mine[n]==sql[n] if n==7 else abs(float(mine[n])-float(sql[n]))<=0.006)]
for n in mine: print(f'Q{n}: sql={sql[n]} pandas={mine[n] if n==7 else round(float(mine[n]),4)}')
assert not bad, f'MISMATCH {bad}'
print('All 12 match')
