"""Bonus: (a) do night users order more by day? (b) 4-week night demand forecast."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import numpy as np, pandas as pd, statsmodels.formula.api as smf
from run_pipeline import connect, OUT
con=connect(); OUT.mkdir(exist_ok=True)

# (a) Day orders per user per 8 weeks, before vs after, night adopters vs never-night users
d=con.execute("""
WITH u AS (SELECT customer_id,
   count(*) FILTER (WHERE daypart='day' AND NOT since_launch) pre_day,
   count(*) FILTER (WHERE daypart='day' AND since_launch) post_day,
   count(*) FILTER (WHERE daypart='night') night FROM orders GROUP BY 1)
SELECT CASE WHEN night>0 THEN 'night user' ELSE 'never night' END seg, count(*) users,
  avg(pre_day) day_orders_pre, avg(post_day) day_orders_post, avg(post_day)-avg(pre_day) change
FROM (SELECT e.customer_id, coalesce(pre_day,0) pre_day, coalesce(post_day,0) post_day, coalesce(night,0) night
      FROM experiment e LEFT JOIN u USING(customer_id)) GROUP BY 1 ORDER BY 1""").df()
d.to_csv(OUT/'bonus_night_users_day.csv',index=False); print(d)

# (b) Forecast: per city, log-linear trend + day-of-week on daily delivered night orders
h=con.execute("SELECT city, CAST(created_ist AS DATE) date, count(*) y FROM orders WHERE daypart='night' GROUP BY 1,2 ORDER BY 1,2").df()
h['date']=pd.to_datetime(h.date); h['t']=(h.date-h.date.min()).dt.days; h['dow']=h.date.dt.day_name()
def fit(tr,te,kind):
    if kind=='naive': # average of the same weekday over the last 4 weeks
        m=tr[tr.t>tr.t.max()-28].groupby('dow').y.mean(); return te.dow.map(m).values
    f=smf.ols(f"np.log(y) ~ C(dow){' + t' if kind=='trend' else ''}",tr).fit(); return np.exp(f.predict(te)).values
bt=[]
for kind in ['trend','flat','naive']:
    err=act=0
    for c,g in h.groupby('city'):
        tr,te=g[g.t<g.t.max()-13],g[g.t>=g.t.max()-13]; err+=np.abs(fit(tr,te,kind)-te.y.values).sum(); act+=te.y.sum()
    bt.append(dict(model=kind,wape_pct=100*err/act))
bt=pd.DataFrame(bt); bt.to_csv(OUT/'bonus_backtest.csv',index=False); print(bt)
best=bt.sort_values('wape_pct').model.iloc[0]
out=[]
for c,g in h.groupby('city'):
    fut=pd.DataFrame({'date':pd.date_range(g.date.max()+pd.Timedelta('1D'),periods=28)})
    fut['t']=(fut.date-h.date.min()).dt.days; fut['dow']=fut.date.dt.day_name()
    p=fit(g,fut,best); resid=np.log(g.y.values)-np.log(fit(g,g,'flat' if best=='naive' else best))
    lo,hi=np.exp(np.quantile(resid,[.1,.9]))
    out.append(fut.assign(city=c,forecast=p,low80=p*lo,high80=p*hi,model=best))
fc=pd.concat(out)[['city','date','forecast','low80','high80','model']]; fc.to_csv(OUT/'bonus_forecast.csv',index=False)
h[['city','date','y']].to_csv(OUT/'bonus_history.csv',index=False)
w=fc.assign(week=(fc.date-fc.date.min()).dt.days//7+1).groupby(['week','city']).forecast.sum().unstack().round(0); print(w)
w.to_csv(OUT/'bonus_forecast_weekly.csv')
