import os, re
from pathlib import Path
import duckdb, pandas as pd, plotly.express as px, streamlit as st

ROOT = Path(__file__).parent
st.set_page_config(page_title="Zippto Night Owl", layout="wide")

@st.cache_data
def load():
    o = pd.read_parquet(ROOT/'data/clean/orders.parquet')
    o['week'] = pd.to_datetime(o.week_start).dt.date
    o['date'] = pd.to_datetime(o.created_ist).dt.date
    o['cm'] = o.net_revenue - o.rider_cost - o.packaging_cost - o.store_cost
    o['on_time'] = (o.delivered_minutes <= o.promised_minutes).astype(int)
    return o

o = load()
st.title("Zippto Night Owl: do late-night orders make money?")

# ---------- filters ----------
s = st.sidebar
s.header("Filters")
cities = s.multiselect("City", sorted(o.city.unique()), sorted(o.city.unique()))
band_list = ['00-04 Night','04-12 Morning','12-17 Afternoon','17-22 Evening','22-24 Late']
bands = s.multiselect("Hour band (IST)", band_list, band_list)
weeks = sorted(o.week.unique())
launch = pd.Timestamp('2026-09-28').date()
w0, w1 = s.select_slider("Weeks (Monday start)", weeks, (launch, weeks[-1]))
groups = s.multiselect("Experiment group", ['control','free_delivery'], ['control','free_delivery'])
f = o[o.city.isin(cities) & o.hour_band.isin(bands) & o.week.between(w0, w1) & o.experiment_group.isin(groups)]
if f.empty:
    st.warning("No orders match these filters."); st.stop()

def kpis(d):
    n = d.groupby('customer_id').size()
    return {'Orders': len(d), 'GMV (₹)': d.gmv.sum(), 'AOV (₹)': d.gmv.mean(), 'Margin / order (₹)': d.cm.mean(),
            'Repeat rate %': 100*(n >= 2).mean(), 'On-time %': 100*d.on_time.mean()}

tabs = st.tabs(["Overview", "Drill-down", "Experiment", "Forecast", "Ask the data"])

with tabs[0]:
    k = kpis(f)
    fmt = ['{:,.0f}', '{:,.0f}', '{:,.2f}', '{:,.2f}', '{:.2f}', '{:.2f}']
    for c, (name, v), form in zip(st.columns(6), k.items(), fmt):
        c.metric(name, form.format(v))
    st.caption("Margin = 22% × (GMV − discount) + delivery fee − rider − packaging − night store cost. "
               "Refunds are not deducted (cost-sheet definition). Repeat rate = customers with 2+ orders inside the current filters. "
               "Night promise is 15 min, day promise is 10 min, so on-time % is not like for like.")
    w = f.groupby(['week','daypart']).agg(orders=('order_id','size'), gmv=('gmv','sum'), aov=('gmv','mean'),
                                          margin_per_order=('cm','mean'), on_time=('on_time','mean')).reset_index()
    w['on_time'] *= 100
    metric = st.selectbox("Weekly trend", ['orders','gmv','aov','margin_per_order','on_time'], index=3)
    st.plotly_chart(px.line(w, x='week', y=metric, color='daypart', markers=True), width='stretch')
    a, b = st.columns(2)
    g = f.groupby(['city','daypart']).cm.mean().reset_index(name='margin per order')
    a.plotly_chart(px.bar(g, x='city', y='margin per order', color='daypart', barmode='group'), width='stretch')
    g = f.groupby('hr').cm.mean().reset_index(name='margin per order')
    b.plotly_chart(px.bar(g, x='hr', y='margin per order', labels={'hr':'hour (IST)'}), width='stretch')

def table(d, by):
    return pd.DataFrame([{by: key, **kpis(g)} for key, g in d.groupby(by)]).round(2)

with tabs[1]:
    st.subheader("City → Store → Day → Orders")
    st.dataframe(table(f, 'city'), hide_index=True, width='stretch')
    city = st.selectbox("City to open", sorted(f.city.unique()))
    d = f[f.city == city]
    st.dataframe(table(d, 'store_id'), hide_index=True, width='stretch')
    store = st.selectbox("Store to open", sorted(d.store_id.unique()))
    d = d[d.store_id == store]
    st.dataframe(table(d, 'date'), hide_index=True, width='stretch')
    day = st.selectbox("Day to open", sorted(d.date.unique(), reverse=True))
    st.dataframe(d[d.date == day][['order_id','created_ist','daypart','gmv','discount','delivery_fee','net_revenue',
                 'rider_cost','store_cost','cm','delivered_minutes','promised_minutes','refund_amt','experiment_group']]
                 .sort_values('created_ist'), hide_index=True, width='stretch')

def csv(name): return pd.read_csv(ROOT/'outputs'/name)

with tabs[2]:
    st.caption("Fixed readout on all assigned users since launch (sidebar filters do not apply).")
    st.info("The free-delivery lift in night orders fades from about +37% in week 1 to about 0% in week 8. Do not project the 8-week average forward.")
    wk = csv('experiment_weekly.csv')
    fig = px.line(wk, x='week', y='lift_pct', markers=True, title='Weekly lift in night orders per user (95% CI)')
    fig.update_traces(error_y=dict(type='data', array=wk.lift_ci_high-wk.lift_pct, arrayminus=wk.lift_pct-wk.lift_ci_low))
    st.plotly_chart(fig, width='stretch')
    st.subheader("Effects"); st.dataframe(csv('experiment_effects.csv').round(4), hide_index=True, width='stretch')
    st.subheader("Randomisation checks"); st.dataframe(csv('experiment_balance.csv').round(4), hide_index=True, width='stretch')
    st.subheader("Adjusted for pre-period behaviour"); st.dataframe(csv('experiment_adjusted.csv').round(4), hide_index=True, width='stretch')

with tabs[3]:
    st.caption("Night orders, next 4 weeks, assuming current policy. Same-weekday average of the last 4 weeks; 80% range from historical residuals.")
    fc, hist = csv('bonus_forecast.csv'), csv('bonus_history.csv')
    c = st.selectbox("Forecast city", sorted(fc.city.unique()))
    both = pd.concat([hist[hist.city == c].rename(columns={'y':'orders'}).assign(series='actual'),
                      fc[fc.city == c].rename(columns={'forecast':'orders'}).assign(series='forecast')])
    st.plotly_chart(px.line(both, x='date', y='orders', color='series'), width='stretch')
    st.dataframe(csv('bonus_backtest.csv').round(2), hide_index=True)

SCHEMA = """Table orders (delivered, cleaned, one row per order): order_id, customer_id, store_id, city, created_ist TIMESTAMP,
hr, daypart ('night'|'day'), hour_band, since_launch BOOLEAN, week_start DATE, gmv, discount, delivery_fee, promo_code,
promised_minutes, delivered_minutes, refund_amt, experiment_group ('control'|'free_delivery'), net_revenue, rider_cost,
packaging_cost, store_cost. Contribution margin = net_revenue - rider_cost - packaging_cost - store_cost."""

def safe_query(sql):
    sql = sql.strip().rstrip(';')
    if ';' in sql or not re.match(r'(?is)^(select|with)\b', sql):
        raise ValueError("Only a single SELECT query is allowed.")
    con = duckdb.connect()
    con.register('src', o)
    con.execute("CREATE TABLE orders AS SELECT * FROM src")
    con.unregister('src')
    con.execute("SET enable_external_access=false")   # no file or network access from generated SQL
    return con.execute(f"SELECT * FROM ({sql}) LIMIT 500").df()

with tabs[4]:
    try: key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception: key = None
    key = key or os.getenv("ANTHROPIC_API_KEY") or st.text_input("Anthropic API key (not stored)", type="password")
    question = st.text_input("Ask a question", placeholder="Which store loses the most on night orders since launch?")
    if st.button("Ask") and question:
        if not key:
            st.warning("Add an API key to use this tab.")
        else:
            try:
                import anthropic
                msg = anthropic.Anthropic(api_key=key).messages.create(
                    model="claude-sonnet-5-5", max_tokens=2000,
                    system="Return only one DuckDB SELECT statement, no markdown. " + SCHEMA,
                    messages=[{"role":"user","content":question}])
                sql = ''.join(b.text for b in msg.content if b.type == 'text')
                sql = re.sub(r'^```(sql)?|```$', '', sql.strip()).strip()
                st.code(sql, language='sql')
                st.dataframe(safe_query(sql), hide_index=True)
                st.caption("AI-written SQL: check it before relying on the answer.")
            except Exception as e:
                st.error(f"Could not answer: {e}")
