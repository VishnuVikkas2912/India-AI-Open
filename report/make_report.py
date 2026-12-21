"""python report/make_report.py  -> report/report.pdf and report/cfo_memo.pdf (run after the pipeline + analyses)."""
import sys, json; from pathlib import Path
ROOT=Path(__file__).parents[1]; sys.path.insert(0,str(ROOT))
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer, PageBreak, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from run_pipeline import connect, questions

for n,f in [('D','DejaVuSans'),('DB','DejaVuSans-Bold')]:
    pdfmetrics.registerFont(TTFont(n,f'/usr/share/fonts/truetype/dejavu/{f}.ttf') if Path('/usr/share/fonts/truetype/dejavu').exists()
                            else TTFont(n, str(ROOT/'report'/f'{f}.ttf')))
pdfmetrics.registerFontFamily('D',normal='D',bold='DB',italic='D',boldItalic='DB')
S=getSampleStyleSheet()
B=ParagraphStyle('b',fontName='D',fontSize=9,leading=12.5,spaceAfter=4)
H=ParagraphStyle('h',fontName='DB',fontSize=12,leading=15,spaceBefore=8,spaceAfter=5,textColor=colors.HexColor('#1b2a5e'))
T=ParagraphStyle('t',parent=H,fontSize=16,leading=20)
C=ParagraphStyle('c',fontName='D',fontSize=7.3,leading=9)
p=lambda s,st=B: Paragraph(s,st)
def tbl(rows,widths):
    t=Table([[Paragraph(f'<b>{x}</b>' if i==0 else str(x),C) for x in r] for i,r in enumerate(rows)],colWidths=widths,repeatRows=1)
    t.setStyle([('GRID',(0,0),(-1,-1),.4,colors.HexColor('#c7ccda')),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8ebf5')),('VALIGN',(0,0),(-1,-1),'TOP')])
    return t
def doc(name,story,margin=42):
    SimpleDocTemplate(str(ROOT/'report'/name),pagesize=A4,leftMargin=margin,rightMargin=margin,topMargin=34,bottomMargin=34,title=name).build(story)

con=connect(); out=lambda n: pd.read_csv(ROOT/'outputs'/n)
links=json.loads((ROOT/'report/links.json').read_text())
econ=out('unit_economics.csv'); eff=out('experiment_effects.csv').set_index('metric'); wk=out('experiment_weekly.csv')
sc=out('scenarios.csv'); adj=out('experiment_adjusted.csv').set_index('metric'); bal=out('experiment_balance.csv')
A={n:df for n,_,_,df in questions(con)}
allc=econ[econ.city=='All cities'].set_index('hour_band'); ni=allc.loc['00-04 Night']
ncity=econ[(econ.city!='All cities')&(econ.hour_band=='00-04 Night')].set_index('city')
nights=con.execute("select count(distinct night_date) from store_nights").fetchone()[0]
dens=con.execute("select city, sum(n_orders)*1.0/count(*) d from store_nights group by 1").df().set_index('city').d
s=sc.groupby(['policy','city'])[['cm_before_store','store_cost','night_pnl','night_orders']].sum()
paid=s.loc['Charge night fee (control behaviour)']; free=s.loc['Free night delivery for all']
now=ni.cm_total; bm=paid.loc[['Bengaluru','Mumbai']].night_pnl.sum()
half={c:paid.loc[c].cm_before_store-paid.loc[c].store_cost/2 for c in ['Gurugram','Hyderabad']}
keep={c:paid.loc[c].store_cost/2/paid.loc[c].cm_before_store for c in half}
vm=paid.cm_before_store.sum()/paid.night_orders.sum(); be=2300/vm
L=lambda v: f"{'−' if v<0 else '+'}₹{abs(v)/1e5:.2f} lakh"
R=lambda v: f"{'−' if v<0 else ''}₹{abs(v):,.2f}"
def ci(m,unit='lift'):
    e=eff.loc[m]; return f"{e.lift_pct:+.1f}% (95% CI {e.lift_ci_low:+.1f} to {e.lift_ci_high:+.1f})"

# ---------------- CFO memo ----------------
memo=[p('To: CFO, Zippto &nbsp;|&nbsp; Re: Midnight to 4 AM delivery &nbsp;|&nbsp; Data: 8 weeks from 28 Sep 2026',C),
 p('Decision: keep night delivery only where orders are dense enough, and end free delivery now',T),
 p(f"Nights lose money today: <b>{R(ni.cm_per_order)} per order</b>, {L(now)} in {nights//7} weeks. Each order earns {R(ni.cm_before_store)} before store cost, so the problem is too few orders per open store, made worse by the fee waiver."),
 p('Do this',H),
 p("1. End free night delivery. Charge ₹25 to everyone."),
 p("2. Keep Bengaluru and Mumbai nights open. They are about break-even with the fee."),
 p(f"3. Gurugram and Hyderabad: cut night stores from 4 to 2 each for a 4-week test. Keep them only if at least {keep['Gurugram']:.0%} and {keep['Hyderabad']:.0%} of night orders respectively survive; otherwise close nights there."),
 p('Evidence',H),
 p(f"<b>1. Density decides it.</b> Night contribution is {R(ni.cm_per_order)} per order against {R(A[6].set_index('daypart').cm_per_order['day'])} by day. A store-night needs about {be:.0f} paid-fee orders to cover its ₹2,300. Actual orders per store-night: Bengaluru {dens['Bengaluru']:.0f}, Mumbai {dens['Mumbai']:.0f}, Gurugram {dens['Gurugram']:.0f}, Hyderabad {dens['Hyderabad']:.0f}."),
 p(f"<b>2. Free delivery does not pay.</b> In a randomised test it raised night orders per user {ci('night orders per user')}, but the lift fell from {wk.lift_pct.iloc[0]:+.0f}% in week 1 to {wk.lift_pct.iloc[-1]:+.0f}% in week {len(wk)}. Total contribution per user (before store cost) fell {ci('total CM per user before store cost')}."),
 p(f"<b>3. The habit case is partly true, but not enough.</b> {A[8].repeat_pct[0]:.0f}% of night customers ordered again at night. But weekly night orders did not grow, and free delivery showed no clear gain in day orders ({ci('day orders per user')})."),
 p('What it is worth (8-week basis, model estimate)',H),
 tbl([['Option','Night profit / loss'],['Today (half of users free)',L(now)],['Free for all',L(free.night_pnl.sum())],['₹25 fee for all, all stores open',L(paid.night_pnl.sum())],
      ['₹25 fee, Bengaluru and Mumbai only',L(bm)],['₹25 fee, plus G and H on 2 stores each, if no orders are lost',L(bm+sum(half.values()))]],[330,160]),
 p('Risks',H),
 p(f"<b>Refunds.</b> The cost sheet leaves them out. Deducting refunded value in full, night falls to {R(ni.cm_if_refunds_deducted)} per order and Bengaluru and Mumbai turn loss-making. Night refund rate is {A[9].set_index('daypart').refund_rate_pct['night']:.1f}% vs {A[9].set_index('daypart').refund_rate_pct['day']:.1f}% by day; fix that first."),
 p("<b>Untested moves.</b> Store consolidation was not tested: longer rides may raise rider cost and delivery time. Users who lose a waiver may order less than the control group did."),
 p("<b>Service.</b> Night looks better on on-time only because it promises 15 minutes (day: 10). Actual night deliveries are slower."),
 p("<b>What we cannot see.</b> Every user got night access, so the data cannot prove night orders are new rather than shifted from other apps or times. Eight weeks is short for judging a habit.")]
doc('cfo_memo.pdf',memo)

# ---------------- report ----------------
r=[p('Zippto Night Owl: are late-night orders making or losing money?',T),
 p(f"Repository: {links['repo']}<br/>Live dashboard: {links['dashboard']}"),
 p(f"<b>Answer: losing, at {R(ni.cm_per_order)} per night order.</b> Positive before store cost ({R(ni.cm_before_store)}); Bengaluru and Mumbai are close to break-even, Gurugram and Hyderabad are far below. Free delivery adds orders at first but the effect fades. See the one-page CFO memo (cfo_memo.pdf)."),
 p('M1. Data quality',H),
 tbl([['Issue','Rows affected','Fix','Rows before → after'],
  ['UTC (legacy_pos, “Z”) mixed with IST (app)','102,224 raw rows','Add 5h30m before dedup and before any night or launch flag','340,249 → 340,249. Without it, night share since launch reads 13.71% instead of 16.89%'],
  ['Duplicate order_id','3,702 extra rows (3,579 orders, 123 refunds)','Keep one row per order_id. 1,845 pairs are app+app, 310 POS+POS, 1,547 app+POS (match only after time conversion)','340,249 → 336,547'],
  ['Test orders (C_TEST_QA, GMV ₹1; includes all 171 rows with discount > GMV)','900 after dedup (917 raw)','Removed','336,547 → 335,647'],
  ['13 city spellings, case and trailing spaces','102,359 raw rows relabelled','Mapped to 4 cities; all agree with the store’s city','13 values → 4'],
  ['Refunds are negative rows (id ends -R), stamped 6h after the order','10,005 rows (10,128 raw)','Netted onto the original order and dated by that order, so night refunds stay night','Not counted as orders'],
  ['Cancelled orders','8,661','Excluded','335,647 − 10,005 refunds − 8,661 → 316,981 delivered'],
  ['Refund larger than amount paid (GMV − discount + fee)','196 orders','Kept and flagged: refunds look to be on pre-discount value','No change'],
  ['Blank delivered_minutes','Only refund and cancelled rows','None needed','No change']],[120,90,165,136]),
 p('M2. Unit economics (since launch)',H),
 p("Net revenue = 22% × (GMV − discount) + delivery fee. Contribution = net revenue − rider cost for the IST hour − ₹7 packaging − store-night cost (₹2,300 × 16 night stores × 56 nights, spread over each store-night’s orders). There were no empty store-nights."),
 tbl([['Hour band','Orders','AOV','Net rev.','Rider','Pack','Store','Margin/order','Refunds deducted']]+
     [[h,f'{x.orders:,.0f}',f'{x.aov:.2f}',f'{x.net_revenue:.2f}',f'{x.rider:.2f}',f'{x.packaging:.0f}',f'{x.store_cost:.2f}',f'{x.cm_per_order:.2f}',f'{x.cm_if_refunds_deducted:.2f}'] for h,x in allc.iterrows()],[86,48,46,50,38,36,42,68,97]),
 Spacer(1,6),
 tbl([['Night by city','Orders','Before store cost','Store cost','Margin/order']]+[[c,f'{x.orders:,.0f}',f'{x.cm_before_store:.2f}',f'{x.store_cost:.2f}',f'{x.cm_per_order:.2f}'] for c,x in ncity.iterrows()],[120,80,110,90,111]),
 p("Full city × hour-band grid: outputs/unit_economics.csv."),
 p('M3. The 12 questions',H)]
def fmtA(n,df):
    d=df.set_index(df.columns[0]) if n in (2,4,5,6,7,9,12) else None
    return {1:lambda:f"{df.iloc[0,0]:,}", 2:lambda:'; '.join(f"{int(x.rnk)}. {c} ₹{x.net_gmv:,.2f}" for c,x in d.iterrows()),
     3:lambda:f"{df.night_share_pct[0]}%", 4:lambda:f"Night ₹{d.aov['night']}, day ₹{d.aov['day']}",
     5:lambda:f"Night {d.on_time_pct['night']}%, day {d.on_time_pct['day']}%", 6:lambda:f"Night ₹{d.cm_per_order['night']}, day ₹{d.cm_per_order['day']}",
     7:lambda:f"{df.city[0]} (₹{df.cm_per_night_order[0]})", 8:lambda:f"{df.repeat_pct[0]}% ({df.repeaters[0]:,} of {df.night_customers[0]:,})",
     9:lambda:f"Night {d.refund_rate_pct['night']}%, day {d.refund_rate_pct['day']}%", 10:lambda:f"{df.iloc[0,0]:,}", 11:lambda:f"{df.iloc[0,0]:,}",
     12:lambda:f"Free {d.per_user['free_delivery']}, control {d.per_user['control']}; lift {d.lift_pct['free_delivery']}%"}[n]()
r+=[tbl([['#','Question','Answer','Query']]+[[n,t,fmtA(n,A[n]),f'sql/03_questions.sql, Q{n}'] for n,t,_,_ in questions(con)],[26,172,223,90]),
 p("Full queries with outputs: outputs/answer_table.md. analysis/verify.py re-computes all 12 in pandas and they match."),
 p('M4. Experiment: free night delivery vs control',H),
 p(f"Unit: assigned user, intent-to-treat (20,902 control, 21,098 free; includes users who never ordered). Sample ratio test p={bal.p_value.iloc[0]:.2f}. City mix, pre-launch order count and spend are balanced. Two checks are not: share active before launch (85.8% vs 86.8%, p={bal.p_value.iloc[3]:.4f}) and tenure (p={bal.p_value.iloc[4]:.3f}). Both gaps are tiny (|standardised difference| ≤ 0.03); regression adjustment for them and city is shown below."),
 tbl([['Metric','Control','Free','Lift % (95% CI)','p','Holm p']]+[[m,f'{e.control:,.4f}',f'{e.free_delivery:,.4f}',f'{e.lift_pct:+.1f} ({e.lift_ci_low:+.1f}, {e.lift_ci_high:+.1f})',f'{e.p_value:.3g}',f'{e.p_holm:.3g}'] for m,e in eff.iterrows()],[182,62,62,115,45,45]),
 p("Margins here exclude the fixed store cost, which does not vary by user. Night AOV and margin per order compare only people who ordered, so read them as descriptive. CUPED uses pre-launch orders.",C),
 p('Adjusted differences (free − control): '+'; '.join(f"{m} {x.adjusted_diff:+.3f} ({x.ci_low:+.3f} to {x.ci_high:+.3f}, p={x.p_value:.3g})" for m,x in adj.iterrows())+'.'),
 KeepTogether([p('Novelty effect',H),
 tbl([['Week']+[str(w) for w in wk.week],['Lift %']+[f'{v:+.1f}' for v in wk.lift_pct],['CI']+[f'{a:+.0f} to {b:+.0f}' for a,b in zip(wk.lift_ci_low,wk.lift_ci_high)]],[55]+[57]*8),
 p("The per-user trend in the treatment effect is negative (p<0.001), and control stays flat, so the decline comes from the free group. The 14.9% average overstates what to expect from here.")]),
 p("<b>Could the result be wrong?</b> Yes in these ways: the small imbalance suggests assignment may not be perfectly random; users share stores and riders, so the groups can affect each other; eight weeks cannot show whether the lift settles at zero; and city-level lifts are exploratory."),
 p('M5. Dashboard',H),
 p("Streamlit app (app.py): orders, GMV, AOV, margin per order, repeat rate and on-time %, filtered by city, hour band, week and experiment group, with City → Store → Day → Order drill-down."),
 p('Bonus',H)]
bd=out('bonus_night_users_day.csv').set_index('seg'); bt=out('bonus_backtest.csv').set_index('model'); fw=out('bonus_forecast_weekly.csv')
r+=[p(f"<b>Do night users order more by day?</b> No. Day orders per user in the 8 weeks since launch: night users {bd.day_orders_post['night user']:.2f}, others {bd.day_orders_post['never night']:.2f}. Change from the 8 weeks before: {bd.change['night user']:+.2f} vs {bd.change['never night']:+.2f}. This is observational, since users choose to order at night."),
 p(f"<b>4-week night demand forecast.</b> Same-weekday average of the last 4 weeks, chosen on a 2-week holdout (weighted error {bt.wape_pct['naive']:.1f}% vs {bt.wape_pct['trend']:.1f}% for a trend model; the gap is small). Orders per week: "+', '.join(f"{c} {fw[c].iloc[0]:,.0f}" for c in fw.columns[1:])+". The same level in each of the 4 weeks; it assumes today’s fee policy and store list."),
 p("<b>Ask the data.</b> A dashboard tab turns a question into a read-only SQL query using an Anthropic API key."),
 p('M7. AI judgment',H),
 p("<b>Where AI helped.</b> Claude profiled the files, wrote the SQL, statistics, dashboard and draft text."),
 p("<b>How it was checked.</b> All 12 answers re-implemented in pandas and matched to SQL (same AI wrote both, so this catches coding errors, not wrong definitions). Dashboard night filter reproduces Q4, Q5, Q6 and Q8. A bootstrap interval (about +10% to +20%) agrees with the formula interval for Q12."),
 p("<b>Where it was wrong.</b> In the regression-adjusted experiment estimate, a code change made the “treatment effect” coefficient mean the effect in Bengaluru only. It reported +0.092 day orders per user (p=0.02), which would have supported the habit claim. It was caught because the night-order figure (0.072) equalled Bengaluru’s city result, not the overall 0.097. After centring the city terms, the day effect is +0.036 (p=0.12). The AI also first said every duplicate needed time conversion to match (only 1,547 pairs do), and once typed −22.52 for −21.52 in a progress note."),
]
doc('report.pdf',r)
