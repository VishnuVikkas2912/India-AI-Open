"""M4: free delivery vs control. Unit = assigned user (intent-to-treat). Writes outputs/experiment_*.csv"""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import numpy as np, pandas as pd
from scipy import stats
from run_pipeline import connect, OUT

con = connect(); OUT.mkdir(exist_ok=True)
o = con.execute("SELECT *, net_revenue-rider_cost-packaging_cost AS cm FROM orders").df()
u = con.execute("SELECT e.customer_id, e.experiment_group g, c.city, c.signup_date FROM experiment e JOIN customers c USING(customer_id)").df().set_index('customer_id')
pre, post = o[~o.since_launch], o[o.since_launch]
night, day = post[post.daypart=='night'], post[post.daypart=='day']
def per_user(s): return s.reindex(u.index).fillna(0)
u['pre_orders']  = per_user(pre.groupby('customer_id').size())
u['pre_gmv']     = per_user(pre.groupby('customer_id').gmv.sum())
u['pre_active']  = (u.pre_orders>0).astype(float)
u['tenure_days'] = (pd.Timestamp('2026-09-28')-pd.to_datetime(u.signup_date)).dt.days
u['night_conv']  = per_user(night.groupby('customer_id').size()).gt(0).astype(float)
u['night_orders']= per_user(night.groupby('customer_id').size())
u['day_orders']  = per_user(day.groupby('customer_id').size())
u['total_orders']= u.night_orders+u.day_orders
u['night_cm']    = per_user(night.groupby('customer_id').cm.sum())
u['day_cm']      = per_user(day.groupby('customer_id').cm.sum())
u['total_cm']    = u.night_cm+u.day_cm
u['total_cm_after_refunds'] = u.total_cm - per_user(post.groupby('customer_id').refund_amt.sum())
C, T = u[u.g=='control'], u[u.g=='free_delivery']

# --- randomisation ---
chi = stats.chisquare([len(C), len(T)])
rows=[('sample ratio (C/T users)', len(C), len(T), np.nan, chi.pvalue)]
for m in ['pre_orders','pre_gmv','pre_active','tenure_days']:
    a,b=C[m],T[m]; smd=(b.mean()-a.mean())/np.sqrt((a.var()+b.var())/2)
    rows.append((m,a.mean(),b.mean(),smd,stats.ttest_ind(a,b,equal_var=False).pvalue))
ct=pd.crosstab(u.city,u.g)
rows.append(('city mix (chi-square)',np.nan,np.nan,np.nan,stats.chi2_contingency(ct).pvalue))
bal=pd.DataFrame(rows,columns=['check','control','free_delivery','std_mean_diff','p_value'])
bal.to_csv(OUT/'experiment_balance.csv',index=False)

# --- effects ---
def diff(name, a, b, va=None, vb=None):
    ma,mb=a.mean(),b.mean(); va=a.var()/len(a) if va is None else va; vb=b.var()/len(b) if vb is None else vb
    d=mb-ma; se=np.sqrt(va+vb)
    # delta-method CI for relative lift
    r=mb/ma; se_r=abs(r)*np.sqrt(va/ma**2+vb/mb**2)
    return dict(metric=name,control=ma,free_delivery=mb,diff=d,ci_low=d-1.96*se,ci_high=d+1.96*se,
                lift_pct=100*(r-1) if ma>0 else np.nan, lift_ci_low=100*(r-1-1.96*se_r) if ma>0 else np.nan,
                lift_ci_high=100*(r-1+1.96*se_r) if ma>0 else np.nan, p_value=2*stats.norm.sf(abs(d/se)))
eff=[diff(n,C[m],T[m]) for n,m in [('night conversion (share of users)','night_conv'),('night orders per user','night_orders'),
  ('day orders per user','day_orders'),('total orders per user','total_orders'),('night CM per user before store cost','night_cm'),
  ('day CM per user','day_cm'),('total CM per user before store cost','total_cm'),('total CM per user after refunds','total_cm_after_refunds')]]
def ratio(df_users, orders, col):  # per-order mean with users as the sampling unit
    g=orders.groupby('customer_id')[col].agg(['sum','count']).reindex(df_users.index).fillna(0)
    R=g['sum'].sum()/g['count'].sum(); res=(g['sum']-R*g['count'])/g['count'].mean()
    return R, res.var()/len(g)
for name,col in [('night AOV (GMV)','gmv'),('night CM per order before store cost','cm')]:
    (ra,va),(rb,vb)=ratio(C,night,col),ratio(T,night,col)
    eff.append(diff(name,pd.Series([ra]),pd.Series([rb]),va,vb))
# CUPED: remove pre-period variation
for m in ['night_orders','total_orders']:
    th=np.cov(u[m],u.pre_orders)[0,1]/u.pre_orders.var(); adj=u[m]-th*(u.pre_orders-u.pre_orders.mean())
    eff.append(diff(f'{m} per user (CUPED)',adj[u.g=='control'],adj[u.g=='free_delivery']))
eff=pd.DataFrame(eff)
# Holm correction across all effect tests
order=eff.p_value.sort_values().index; adj=np.maximum.accumulate([min(1,eff.p_value[i]*(len(eff)-k)) for k,i in enumerate(order)])
eff.loc[order,'p_holm']=adj
eff.to_csv(OUT/'experiment_effects.csv',index=False)

# --- novelty: weekly lift, first vs second half, per-user linear trend ---
wk=((night.created_ist-pd.Timestamp('2026-09-28')).dt.days//7)+1
W=night.assign(wk=wk).groupby(['customer_id','wk']).size().unstack(fill_value=0).reindex(u.index,fill_value=0)
weekly=pd.DataFrame([dict(week=int(w),**diff('w',W.loc[C.index,w],W.loc[T.index,w])) for w in W.columns]).drop(columns='metric')
weekly.to_csv(OUT/'experiment_weekly.csv',index=False)
half=W[[5,6,7,8]].mean(axis=1)-W[[1,2,3,4]].mean(axis=1)
x=W.columns.values.astype(float); x-=x.mean(); slope=pd.Series(W.values@x/(x**2).sum(),index=W.index)
nov=pd.DataFrame([diff('change wk5-8 minus wk1-4 (orders/user/week)',half[C.index],half[T.index]),
                  diff('linear trend per week',slope[C.index],slope[T.index])])[['metric','control','free_delivery','diff','ci_low','ci_high','p_value']]
nov.to_csv(OUT/'experiment_novelty.csv',index=False)

# --- city (exploratory) + bootstrap sanity check ---
city=pd.DataFrame([dict(city=c,**diff('n',C[C.city==c].night_orders,T[T.city==c].night_orders)) for c in sorted(u.city.unique())]).drop(columns='metric')
city.to_csv(OUT/'experiment_city.csv',index=False)
rng=np.random.default_rng(7); a,b=C.night_orders.values,T.night_orders.values
boot=[rng.choice(b,len(b)).mean()/rng.choice(a,len(a)).mean()-1 for _ in range(3000)]

# --- policy scenarios: everyone pays vs everyone free (scaled to all assigned users, 8 weeks) ---
sn=con.execute("SELECT city, sum(cost) store FROM store_nights GROUP BY 1").df().set_index('city').store
sc=[]
for g,name in [('control','Charge night fee (control behaviour)'),('free_delivery','Free night delivery for all')]:
    for c in sorted(u.city.unique()):
        mask=(u.g==g)&(u.city==c); scale=(u.city==c).sum()/mask.sum()
        n=u[mask].night_orders.sum()*scale; cm=u[mask].night_cm.sum()*scale
        sc.append(dict(policy=name,city=c,night_orders=n,cm_before_store=cm,store_cost=sn[c],night_pnl=cm-sn[c],
                       day_cm=u[mask].day_cm.sum()*scale))
sc=pd.DataFrame(sc); sc.to_csv(OUT/'scenarios.csv',index=False)

if __name__=='__main__':
    pd.set_option('display.width',250)
    for n,d in [('balance',bal),('effects',eff),('weekly',weekly),('novelty',nov),('city',city),('scenarios',sc)]:
        print('\n##',n); print(d.round(5).to_string(index=False))
    print(sc.groupby('policy').sum(numeric_only=True))
    print('bootstrap lift CI', np.percentile(boot,[2.5,97.5]))

# --- regression adjustment (Lin estimator) for the small pre-period imbalance ---
import statsmodels.formula.api as smf
d=u.assign(t=(u.g=='free_delivery').astype(float))
for c in ['pre_orders','pre_active','tenure_days']: d[c+'_c']=d[c]-d[c].mean()
# Centre EVERY covariate (incl. city dummies) so the coefficient on t is the average effect, not one city's.
cov=['pre_orders_c','pre_active_c','tenure_days_c']
for city_name in sorted(u.city.unique())[1:]:
    col='city_'+city_name; d[col]=(d.city==city_name)-(d.city==city_name).mean(); cov.append(col)
adj=[]
for m in ['night_orders','night_conv','day_orders','total_cm']:
    f=smf.ols(f'{m} ~ t*({'+'.join(cov)})',d).fit(cov_type='HC2')
    lo,hi=f.conf_int().loc['t']; adj.append(dict(metric=m,adjusted_diff=f.params['t'],ci_low=lo,ci_high=hi,p_value=f.pvalues['t']))
adj=pd.DataFrame(adj); adj.to_csv(OUT/'experiment_adjusted.csv',index=False)
if __name__=='__main__': print('\n## adjusted\n',adj.to_string(index=False))
