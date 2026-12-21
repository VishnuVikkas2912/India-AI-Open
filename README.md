# Zippto Night Owl: are late-night orders making or losing money?

**Losing: −₹21.52 per night order** (since 28 Sep 2026), against +₹97.17 by day. Before night store cost each night order earns +₹48.71.

- Live dashboard: _add link_
- Report: [report/report.pdf](report/report.pdf)
- CFO memo (1 page): [report/cfo_memo.pdf](report/cfo_memo.pdf)
- Answers with queries: [outputs/answer_table.md](outputs/answer_table.md)

## Reproduce
```bash
pip install -r requirements.txt
python run_pipeline.py          # downloads the data, cleans it, answers the 12 questions
python analysis/experiment.py   # free delivery vs control
python analysis/bonus.py        # day ordering + 4-week forecast
python analysis/verify.py       # pandas cross-check of the 12 answers
python report/make_report.py    # PDFs
streamlit run app.py
```

## Layout
`sql/` cleaning, model, the 12 questions, unit economics · `analysis/` experiment, bonus, checks · `app.py` dashboard

## Key decisions
- UTC rows are shifted to IST before de-duplication and before any night or launch flag.
- Refunds are netted onto, and dated by, the original order.
- Headline margin follows the cost sheet (refunds not deducted); the refund-deducted figure is reported beside it.
- Night store cost includes every night-enabled store on every night since launch.
