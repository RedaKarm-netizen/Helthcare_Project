"""Dash version of the dashboard.

    python dashboard/app.py           # all appointments
    python dashboard/app.py --sample  # 200-row sample

Serves http://127.0.0.1:8050 and shares its numbers with the HTML dashboard through dashboard/core.py.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402

SECTIONS = [
    ("trends", "Trends", "How the no-show rate and the number of appointments move over the six weeks of data."),
    ("patients", "Patient and appointment characteristics", "Whiskers show the 95% range: wide whiskers mean few appointments."),
    ("places", "Neighbourhoods", "Bar charts instead of a map (the data has no coordinates). Neighbourhood = clinic location."),
    ("predictions", "Prediction results", "Scores come from a model that never saw the appointment it scores. They rank risk; they are not probabilities."),
]
RESPONSIBLE = [
    "Decision support only: use the scores to decide who gets an extra reminder or confirmation call, never to refuse, delay or de-prioritise care.",
    "The score ranks, it does not predict: the high-risk group catches about 4 in 10 no-shows and about 6 in 10 of the people flagged would have come anyway.",
    "One cut-off flags many more young people than older people (see the fairness chart). Review regularly.",
    "Six weeks of data, one region, no appointment type, neighbourhood = clinic location: patterns are associations, not proven causes.",
]


def load_payload(sample: bool) -> dict:
    """Read the files and build every segment's numbers and charts (same code as the HTML dashboard)."""
    data = ROOT / "data" / "processed" / ("sample_200.csv" if sample else "clean_appointments.csv")
    out = ROOT / "outputs" / "model"
    df = core.load_dashboard_data(data, out / "predictions.csv")
    metrics = core.load_metrics(out / "model_metrics.json")
    fairness = pd.read_csv(out / "fairness_metrics_top20.csv")
    return core.build_dashboard(df, metrics, fairness, "Sample view" if sample else "Full data",
                                "Risk scores come from predictions.csv.")


def view_content(payload: dict, segment: str, html, dcc) -> list:
    """Turn one segment into Dash components. (html and dcc are Dash's modules; passed in so this stays easy to test.)"""
    v = payload["views"][segment]
    children = []
    if v["note"]:
        children.append(html.Div(v["note"], className="muted"))
    children.append(html.Div([html.Div([html.Div(t["label"], className="label"), html.Div(t["value"], className="value"),
                                        html.Div(t["sub"], className="sub")], className="tile") for t in v["tiles"]], className="tiles"))
    for sid, title, blurb in SECTIONS:
        children.append(html.H2(title))
        children.append(html.Div(blurb, className="muted"))
        if sid == "predictions":
            children.append(html.Div([html.Div([html.Div(t["label"], className="label"), html.Div(t["value"], className="value"),
                                                html.Div(t["sub"], className="sub")], className="tile") for t in v["pred_tiles"]],
                                     className="tiles", style={"marginTop": "10px"}))
        cards = []
        for spec in v["sections"][sid]:
            body = [dcc.Graph(figure=core.to_plotly(spec), config={"displayModeBar": False}, style={"height": f"{core.to_plotly(spec)['layout']['height']}px"})]
            if spec.get("note"):
                body.append(html.P(spec["note"], className="note"))
            cards.append(html.Div(body, className="card wide" if spec.get("wide") else "card"))
        children.append(html.Div(cards, className="grid"))
    return children


def evaluation_content(ev: dict, html) -> list:
    """Model-level evaluation block for the Dash layout (same data as the HTML dashboard)."""
    conf = ev["confusion"]
    head = html.Tr([html.Th(conf["head"])] + [html.Th(c) for c in conf["columns"]])
    rows = []
    for r in conf["rows"]:
        cells = [html.Th(r["label"], scope="row")]
        for c in r["cells"]:
            cells.append(html.Td([html.Span(c["value"], className="cm-n"), html.Span(c["sub"], className="cm-sub")],
                                 className="cm-cell cm-" + c["tone"]))
        rows.append(html.Tr(cells))
    return [
        html.H2("Model evaluation"),
        html.Div(ev["blurb"], className="muted"),
        html.Div([html.Div([html.Div(t["label"], className="label"), html.Div(t["value"], className="value"),
                            html.Div(t["sub"], className="sub")], className="tile") for t in ev["tiles"]], className="tiles eval-six",
                 style={"marginTop": "14px"}),
        html.Div([html.H3(conf["title"]), html.P(conf["subtitle"], className="sub"),
                  html.Div([html.Table([html.Thead(head), html.Tbody(rows)], className="cm")], className="cm-scroll"),
                  html.P(conf["note"], className="note")], className="card wide eval-card", style={"marginTop": "16px"}),
    ]


def build_app(payload: dict):
    """Create the Dash app: a layout plus one callback."""
    from dash import Dash, Input, Output, dcc, html   # imported here so the rest of the file works without Dash installed

    meta = payload["meta"]
    app = Dash(__name__, title=meta["title"])
    banner = []
    if meta["is_sample"]:
        banner = [html.Div("Sample view: 200 real appointments used to test the layout and format. Percentages are noisy; do not draw conclusions.",
                           className="banner")]
    app.layout = html.Div([
        html.H1(meta["title"]),
        html.Div(f"{meta['label']} · {meta['rows']:,} appointments · {meta['date_from']} to {meta['date_to']} · overall no-show rate {meta['overall_rate']:.1f}%",
                 className="muted"),
        html.Div(f"Model: {meta['best_model']} · held-out ROC-AUC {meta['test_roc_auc']:.3f}, PR-AUC {meta['test_pr_auc']:.3f}", className="muted"),
        *banner,
        html.Div([html.Label("Show", htmlFor="segment"),
                  html.Div(dcc.Dropdown(id="segment", options=[{"label": s, "value": s} for s in payload["segments"]],
                                        value=payload["segments"][0], clearable=False), className="dropdown")], className="controls"),
        html.Div(id="content"),
        *evaluation_content(payload["evaluation"], html),
        html.Div([html.H2("Responsible use and limits", style={"marginTop": "0"}), html.Ul([html.Li(x) for x in RESPONSIBLE])], className="responsible"),
    ], className="page")

    @app.callback(Output("content", "children"), Input("segment", "value"))
    def update(segment):
        return view_content(payload, segment, html, dcc)

    app._update = update          # kept so tests can call the callback directly
    return app


def main():
    ap = argparse.ArgumentParser(description="Run the Dash no-show dashboard.")
    ap.add_argument("--sample", action="store_true", help="use only the 200-row sample")
    ap.add_argument("--port", type=int, default=8050)
    args = ap.parse_args()
    try:
        app = build_app(load_payload(args.sample))
    except ImportError:
        sys.exit("Dash is not installed. Run:  pip install -r requirements.txt   (or just open dashboard/noshow_dashboard.html)")
    print(f"Open http://127.0.0.1:{args.port} in your browser. Stop with Ctrl+C.")
    run = getattr(app, "run", None) or app.run_server          # Dash 2.x/3.x name it run(); older versions run_server()
    run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()
