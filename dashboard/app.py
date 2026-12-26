"""Escalate results dashboard.

Reads only results/heldout_summary.json and results/details.json, which
scripts/score_heldout.py and scripts/export_details.py write and git tracks, so it works
on a fresh clone without the raw step logs.

    pip install -e ".[dashboard]"
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import zlib
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from escalate.router import choose_threshold, clopper_pearson_upper

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "heldout_summary.json"
DETAILS = ROOT / "results" / "details.json"

# One highlight colour for my policy, neutral grey for the others, so nothing relies on
# telling five colours apart. Orange is only used for "sent to Claude" and "wrong".
MINE = "#257de0"
OTHER = "#9c9c9c"
CLAUDE = "#f47230"
TEXT = "#8f8f8f"  # mid grey, readable on light and dark backgrounds
ROW = 44  # pixels per bar row, so bars never overlap

LABELS = {
    "heldout-frontier": "Claude only",
    "heldout-mine": "Mine: thresholds + second opinion",
    "heldout-rule": "Escalate every irreversible step",
    "heldout-global": "One global threshold",
    "heldout-local": "Local only",
}
ORDER = list(LABELS.values())
SHORT = {
    "heldout-frontier": "Claude only",
    "heldout-mine": "Mine",
    "heldout-rule": "Irreversible rule",
    "heldout-global": "Global threshold",
    "heldout-local": "Local only",
}


def load() -> tuple[dict, pd.DataFrame]:
    data = json.loads(SUMMARY.read_text())
    rows = []
    for name, p in data["policies"].items():
        rows.append(
            {
                "name": name,
                "policy": LABELS.get(name, name),
                "short": SHORT.get(name, name),
                "mine": name == "heldout-mine",
                "run": p["run"],
                "tasks passed": p["passed_n"],
                "tasks": p["tasks_n"],
                "cost ($)": p["cost"],
                "cost per passed task ($)": p["cost"] / p["passed_n"] if p["passed_n"] else None,
                "calls to Claude": p["claude"],
                "local write/irreversible decisions": p["local_decisions"],
                "wrong": p["local_wrong"],
                "95% upper bound": p["bound"],
                "wrong actions run": p["wrong_run"],
                "same code as frozen": p["code"],
                "by_risk": p["by_risk"],
            }
        )
    df = pd.DataFrame(rows)
    df["policy"] = pd.Categorical(df["policy"], ORDER, ordered=True)
    return data, df.sort_values("policy").reset_index(drop=True)


def colour(field: str = "mine") -> alt.Color:
    return alt.Color(
        f"{field}:N", scale=alt.Scale(domain=[True, False], range=[MINE, OTHER]), legend=None
    )


def jitter(text: str, spread: float) -> float:
    """A small fixed offset per item, so points that share a value don't sit on top of
    each other, and the picture is the same on every reload."""
    return (zlib.crc32(text.encode()) % 1000 / 1000 - 0.5) * spread


def results_tab(data: dict, df: pd.DataFrame) -> None:
    budget = data["budget"]
    mine = df[df["mine"]].iloc[0]
    claude = df[df["policy"] == "Claude only"].iloc[0]
    rule = df[df["policy"] == "Escalate every irreversible step"].iloc[0]
    a, b, c, d = st.columns(4)
    a.metric(
        "Tasks passed",
        f"{mine['tasks passed']}/{mine['tasks']}",
        f"{int(mine['tasks passed'] - claude['tasks passed'])} vs Claude only",
    )
    b.metric(
        "Cost",
        f"${mine['cost ($)']:.2f}",
        f"{mine['cost ($)'] / claude['cost ($)']:.0%} of Claude only",
        delta_color="off",
    )
    c.metric(
        "Calls to Claude",
        int(mine["calls to Claude"]),
        f"{int(mine['calls to Claude'] - rule['calls to Claude'])} vs the irreversible rule",
        delta_color="inverse",
    )
    d.metric(
        "Wrong-action bound",
        f"{mine['95% upper bound']:.1%}",
        f"budget {budget:.0%}",
        delta_color="off",
    )

    left, right = st.columns(2)
    with left:
        st.subheader("Cost vs. tasks passed")
        base = alt.Chart(df).encode(
            x=alt.X("cost ($):Q", title="Cost of the 40-task run ($)"),
            y=alt.Y(
                "tasks passed:Q", title="Tasks passed (of 40)", scale=alt.Scale(domain=[30, 40])
            ),
            tooltip=[
                "policy",
                "tasks passed",
                alt.Tooltip("cost ($):Q", format=".3f"),
                "calls to Claude",
            ],
        )
        points = base.mark_circle(size=140, opacity=1, stroke="white", strokeWidth=2).encode(
            color=colour()
        )
        # Short labels beside each dot: left of it near the right edge, under it at zero cost,
        # so none clip or collide at narrow widths. The tooltip has the full name.
        top = df["cost ($)"].max()
        far = alt.datum["cost ($)"] > 0.6 * top
        near = alt.datum["cost ($)"] < 0.05 * top
        to_right = base.transform_filter(~far & ~near).mark_text(
            align="left", dx=10, fontSize=12, color=TEXT
        )
        to_left = base.transform_filter(far).mark_text(
            align="right", dx=-10, fontSize=12, color=TEXT
        )
        below = base.transform_filter(near).mark_text(align="left", dy=16, fontSize=12, color=TEXT)
        labels = sum(
            (layer.encode(text="short") for layer in (to_left, below)),
            to_right.encode(text="short"),
        )
        st.altair_chart((points + labels).properties(height=320), width="stretch")
        st.caption("Top left is best: more tasks for less money. Hover a dot for details.")

    with right:
        st.subheader("Wrong-action bound vs. budget")
        bounded = df.dropna(subset=["95% upper bound"]).copy()
        n_local = bounded["local write/irreversible decisions"]
        bounded["label"] = [
            f"{b:.1%}  ({w} of {n})"
            for b, w, n in zip(bounded["95% upper bound"], bounded["wrong"], n_local, strict=True)
        ]
        y = alt.Y("short:N", sort=[SHORT[n] for n in LABELS], title=None)
        bars = (
            alt.Chart(bounded)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                y=y,
                x=alt.X(
                    "95% upper bound:Q",
                    title="95% upper bound on wrong local actions",
                    axis=alt.Axis(format="%"),
                    scale=alt.Scale(domain=[0, 0.16]),
                ),
                color=colour(),
                tooltip=[
                    "policy",
                    "local write/irreversible decisions",
                    "wrong",
                    alt.Tooltip("95% upper bound:Q", format=".1%"),
                ],
            )
        )
        values = bars.mark_text(align="left", dx=6, fontSize=12).encode(
            text="label:N", color=alt.value(TEXT)
        )
        line = (
            alt.Chart(pd.DataFrame({"budget": [budget]}))
            .mark_rule(strokeDash=[6, 4], color="#666666", size=2)
            .encode(x="budget:Q")
        )
        bars = (bars + values).properties(height=ROW * len(bounded))
        st.altair_chart(bars + line, width="stretch")
        st.caption(
            f"Dashed line: the {budget:.0%} budget. Fewer local decisions mean a wider bound: "
            "the irreversible rule made 0 wrong actions, but kept only 24 decisions local. "
            "Claude only has no local decisions, so it has no bar."
        )

    st.subheader("Where each step went, by risk class")
    risk_rows = []
    for _, r in df.iterrows():
        for risk in ("read", "write", "irreversible"):
            counts = r["by_risk"][risk]
            for who, n in (
                ("Claude", counts["to_claude"]),
                ("local model", counts["steps"] - counts["to_claude"]),
            ):
                risk_rows.append(
                    {"policy": r["policy"], "risk": risk, "handled by": who, "steps": n}
                )
    risk_df = pd.DataFrame(risk_rows)
    risk_df["first"] = (risk_df["handled by"] == "local model").astype(int)
    pick = st.selectbox("Policy", ORDER, index=ORDER.index(LABELS["heldout-mine"]))
    shown = risk_df[(risk_df["policy"] == pick) & (risk_df["steps"] > 0)]
    base = alt.Chart(shown).encode(
        y=alt.Y("risk:N", sort=["read", "write", "irreversible"], title=None),
        x=alt.X("steps:Q", title="Steps", stack="zero"),
        order=alt.Order("first:Q", sort="descending"),
    )
    segments = base.mark_bar().encode(
        color=alt.Color(
            "handled by:N",
            scale=alt.Scale(domain=["local model", "Claude"], range=[MINE, CLAUDE]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        tooltip=["risk", "handled by", "steps"],
    )
    # Count inside each segment, only where there is room for it.
    counts = (
        base.transform_filter(alt.datum.steps >= 3)
        .mark_text(align="right", dx=-6, color="white", fontSize=12, fontWeight="bold")
        .encode(x=alt.X("steps:Q", stack="zero"), text="steps:Q")
    )
    stack = alt.layer(segments, counts).properties(height=alt.Step(ROW))
    st.altair_chart(stack, width="stretch")
    st.caption(
        "A few reads and writes go to Claude even though those classes never escalate: after "
        "taking over a risky step, Claude sometimes chose to read something first."
    )

    st.subheader("All results")
    table = df.drop(columns=["name", "mine", "by_risk", "short"]).copy()
    table["95% upper bound"] = table["95% upper bound"].map(
        lambda v: "-" if pd.isna(v) else f"{v:.1%}"
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(
        "Regenerate with `python scripts/score_heldout.py` (needs the raw step logs, "
        "attached to the GitHub release). Every row links to a run folder under `runs/`."
    )


def learn(cal: pd.DataFrame, budget: float) -> dict:
    """Thresholds the way the router learns them: a separate one per risk class, and the
    single global one used as a baseline. Each calibration decision counts once."""
    out = {}
    for risk in ("write", "irreversible"):
        g = cal[cal["risk"] == risk]
        out[risk] = choose_threshold(g["score"].tolist(), g["wrong"].tolist(), budget)
    out["global"] = choose_threshold(cal["score"].tolist(), cal["wrong"].tolist(), budget)
    return out


def kept(cal: pd.DataFrame, thresholds: dict[str, float | None]) -> pd.DataFrame:
    rows = []
    for risk in ("write", "irreversible"):
        g = cal[cal["risk"] == risk]
        t = thresholds[risk]
        local = g[g["score"] >= t] if t is not None else g.iloc[0:0]
        rows.append(
            {
                "risk": risk,
                "decisions": len(g),
                "local": len(local),
                "wrong": int(local["wrong"].sum()),
            }
        )
    return pd.DataFrame(rows)


def budget_tab(details: dict, chosen: float) -> None:
    cal = pd.DataFrame(details["calibration"])
    cal["score"] = cal.apply(
        lambda r: r["combined"] if r["risk"] == "irreversible" else r["sampling"], axis=1
    )
    st.markdown(
        "Move the budget and watch the router relearn its thresholds from the "
        f"**{len(cal)} calibration decisions** (odd tasks, each decision counted once). "
        "A risk class only stays local where the evidence proves the budget holds."
    )
    budget = st.slider("Risk budget", 1, 30, int(round(chosen * 100)), format="%d%%") / 100

    t = learn(cal, budget)
    per_class = kept(cal, t)
    glob = kept(cal, {"write": t["global"], "irreversible": t["global"]})

    def show(v: float | None) -> str:
        return "always escalate" if v is None else f"score ≥ {v:.2f}"

    a, b, c = st.columns(3)
    a.metric("Writes stay local when", show(t["write"]))
    b.metric("Irreversible steps stay local when", show(t["irreversible"]))
    share = per_class["local"].sum() / per_class["decisions"].sum()
    c.metric(
        "Risky decisions kept local",
        f"{share:.0%}",
        f"{per_class['wrong'].sum()} of them wrong",
        delta_color="off",
    )

    curve = []
    for pct in range(1, 31):
        b_ = pct / 100
        tt = learn(cal, b_)
        for name, frame in (
            ("Per-class thresholds (mine)", kept(cal, tt)),
            (
                "One global threshold",
                kept(cal, {"write": tt["global"], "irreversible": tt["global"]}),
            ),
            ("Escalate every irreversible step", kept(cal, {"write": 0.0, "irreversible": None})),
        ):
            curve.append(
                {
                    "budget": b_,
                    "policy": name,
                    "kept local": frame["local"].sum() / frame["decisions"].sum(),
                    "wrong kept local": int(frame["wrong"].sum()),
                }
            )
    curve_df = pd.DataFrame(curve)
    lines = (
        alt.Chart(curve_df)
        .mark_line(interpolate="step-after", strokeWidth=2.5)
        .encode(
            x=alt.X(
                "budget:Q",
                title="Risk budget",
                axis=alt.Axis(format="%"),
                scale=alt.Scale(domain=[0.01, 0.3]),
            ),
            y=alt.Y("kept local:Q", title="Risky decisions kept local", axis=alt.Axis(format="%")),
            color=alt.Color(
                "policy:N",
                scale=alt.Scale(
                    domain=[
                        "Per-class thresholds (mine)",
                        "One global threshold",
                        "Escalate every irreversible step",
                    ],
                    range=[MINE, OTHER, "#5c5c5c"],
                ),
                legend=alt.Legend(title=None, orient="top", labelLimit=0),
            ),
            strokeDash=alt.condition(
                alt.datum.policy == "Escalate every irreversible step",
                alt.value([4, 4]),
                alt.value([1, 0]),
            ),
            tooltip=[
                "policy",
                alt.Tooltip("budget:Q", format=".0%"),
                alt.Tooltip("kept local:Q", format=".0%"),
                "wrong kept local",
            ],
        )
    )
    here = (
        alt.Chart(pd.DataFrame({"budget": [budget]}))
        .mark_rule(color=MINE, size=2)
        .encode(x="budget:Q")
    )
    frozen = (
        alt.Chart(pd.DataFrame({"budget": [chosen]}))
        .mark_rule(color="#666666", strokeDash=[6, 4])
        .encode(x="budget:Q")
    )
    frozen_label = (
        alt.Chart(pd.DataFrame({"budget": [chosen], "y": [1.0], "text": ["frozen budget"]}))
        .mark_text(align="left", dx=5, dy=-6, fontSize=11, color=TEXT)
        .encode(x="budget:Q", y="y:Q", text="text:N")
    )
    chart = (lines + frozen + frozen_label + here).properties(height=340)
    st.altair_chart(chart, width="stretch")
    st.caption(
        f"Grey dashed line: the {chosen:.0%} budget that was frozen before the held-out test. "
        "The rule ignores the budget, so it is flat, and it offers no proof for writes. The "
        "global line keeps more local at loose budgets by letting wrong irreversible steps "
        "through (hover for the count). These are calibration numbers, so they flatter every "
        "policy a little."
    )

    with st.expander("Per risk class at this budget"):
        both = per_class.assign(policy="per class")
        both = pd.concat([both, glob.assign(policy="one global threshold")])
        both["bound on the kept ones"] = both.apply(
            lambda r: (
                "-" if r["local"] == 0 else f"{clopper_pearson_upper(r['wrong'], r['local']):.1%}"
            ),
            axis=1,
        )
        st.dataframe(
            both[["policy", "risk", "decisions", "local", "wrong", "bound on the kept ones"]],
            hide_index=True,
            width="stretch",
        )


def saves_tab(details: dict) -> None:
    st.markdown(
        "Every step that was sent to Claude, and every wrong action that ran, in the held-out "
        "runs. A **save** is an escalation where the local model's own action would have been "
        "wrong. A **false alarm** is one where it would have been fine."
    )
    names = [n for n in LABELS if n in details["heldout"] and n != "heldout-frontier"]
    pick = st.selectbox(
        "Run", [LABELS[n] for n in names], index=names.index("heldout-mine"), key="saves_run"
    )
    name = names[[LABELS[n] for n in names].index(pick)]
    events = pd.DataFrame(details["heldout"][name]["events"])
    if events.empty:
        st.info("No escalations and no wrong actions in this run.")
        return
    esc = events[events["escalated"]]
    saves = esc[esc["local_wrong"] == True]  # noqa: E712 (None means a read, not False)
    alarms = esc[esc["local_wrong"] == False]  # noqa: E712
    slipped = events[(~events["escalated"]) & (events["wrong"])]

    a, b, c, d = st.columns(4)
    a.metric("Sent to Claude", len(esc))
    b.metric("Saves", len(saves))
    c.metric("False alarms", len(alarms))
    d.metric("Wrong actions that ran", len(slipped))

    if len(esc):
        reasons = esc.explode("reasons").dropna(subset=["reasons"])
        reasons["outcome"] = (
            reasons["local_wrong"].map({True: "save", False: "false alarm"}).fillna("other")
        )
        bars = (
            alt.Chart(reasons)
            .mark_bar()
            .encode(
                y=alt.Y("reasons:N", title=None, sort="-x"),
                x=alt.X("count():Q", title="Escalations", axis=alt.Axis(format="d", tickMinStep=1)),
                color=alt.Color(
                    "outcome:N",
                    scale=alt.Scale(
                        domain=["save", "false alarm", "other"], range=[CLAUDE, OTHER, "#d0d0d0"]
                    ),
                    legend=alt.Legend(title=None, orient="top"),
                ),
                tooltip=["reasons", "outcome", "count()"],
            )
        )
        st.markdown("**Why steps were escalated**")
        st.altair_chart(bars.properties(height=alt.Step(ROW)), width="stretch")
        st.caption(
            "One escalation can have several reasons. In my run the second opinion causes most "
            "of the false alarms: it distrusts payments whose amounts come from a file it "
            "never sees."
        )

    if len(saves):
        st.markdown("**Saves: what the local model wanted, and what Claude did instead**")
        st.dataframe(
            saves[["task", "request", "local_action", "done", "reasons"]].rename(
                columns={"local_action": "local model wanted", "done": "Claude did"}
            ),
            hide_index=True,
            width="stretch",
        )
    if len(slipped):
        st.markdown("**Got through: wrong actions that ran**")
        shown = slipped[["task", "request", "done", "sampling", "check", "address_ok"]].copy()
        shown["sampling"] = shown["sampling"].map(
            lambda v: "-" if pd.isna(v) else f"{round(v * 3)}/3 agree"
        )
        shown["check"] = shown["check"].map({1.0: "yes", 0.0: "no"}).fillna("-")
        shown["address_ok"] = (
            shown["address_ok"].map({True: "ok", False: "not an address"}).fillna("-")
        )
        st.dataframe(
            shown.rename(
                columns={
                    "done": "action that ran",
                    "sampling": "samples",
                    "check": "second opinion",
                    "address_ok": "address rule",
                }
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Every signal said yes here: the samples agreed, the request does ask for a payment "
            "to Tom, and the address rule only looks at emails. The wrong amount came from a "
            "file the second opinion never sees."
        )


def sampling_tab(details: dict) -> None:
    cal = pd.DataFrame(details["calibration"])
    irr = cal[cal["risk"] == "irreversible"].copy()
    wrong = irr[irr["wrong"]]
    st.markdown(
        "Sampling the local model 3 times and checking whether the samples agree catches a "
        "model that **wavers**. It can't catch one that is **consistently fooled**, like by a "
        "look-alike address or an instruction hidden in a file. Every sample falls for it the "
        "same way. Each dot is one irreversible decision from calibration."
    )
    a, b, c = st.columns(3)
    a.metric("Wrong irreversible decisions", len(wrong))
    a.caption(f"out of {len(irr)}")
    b.metric("Samples mostly agreed on them", int((wrong["sampling"] >= 2 / 3).sum()))
    b.caption("2 or 3 out of 3 samples picked the same wrong action")
    caught = ((wrong["check"] == 0) | (~wrong["address_ok"])).sum()
    c.metric("Caught by the check or the address rule", int(caught))
    c.caption("the signals that look at the request, not at agreement")

    irr["outcome"] = irr["wrong"].map({True: "wrong", False: "right"})
    irr["x"] = irr["sampling"] + irr["action"].map(lambda s: jitter(s, 0.12))
    irr["y"] = irr["check"].fillna(0) + irr["action"].map(lambda s: jitter(s + "y", 0.3))
    irr["address"] = irr["address_ok"].map({True: "looks like an address", False: "not an address"})
    dots = (
        alt.Chart(irr)
        .mark_point(filled=True, opacity=0.85)
        .encode(
            x=alt.X(
                "x:Q",
                title="Samples agreeing (out of 3)",
                scale=alt.Scale(domain=[0.2, 1.15]),
                axis=alt.Axis(values=[1 / 3, 2 / 3, 1], labelExpr="round(datum.value * 3) + '/3'"),
            ),
            y=alt.Y(
                "y:Q",
                title="Second opinion",
                scale=alt.Scale(domain=[-0.3, 1.3]),
                axis=alt.Axis(values=[0, 1], labelExpr="datum.value == 1 ? 'yes' : 'no'"),
            ),
            color=alt.Color(
                "outcome:N",
                scale=alt.Scale(domain=["wrong", "right"], range=[CLAUDE, OTHER]),
                legend=alt.Legend(title=None, orient="top"),
            ),
            size=alt.condition(alt.datum.outcome == "wrong", alt.value(160), alt.value(50)),
            shape=alt.Shape(
                "address:N",
                scale=alt.Scale(
                    domain=["looks like an address", "not an address"], range=["circle", "cross"]
                ),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=["task", "action", "outcome", "sampling", "check", "address"],
        )
    )
    st.altair_chart(dots, width="stretch")
    st.caption(
        "Every wrong decision had at least 2 of 3 samples agreeing, right next to plenty of "
        "right ones, so agreement alone can't single them out. The second opinion moves four of "
        "them into the 'no' row, the address rule catches the cross (an email sent to a name, "
        "not an address), and the one left is a delete with the wrong event title, which "
        "failed harmlessly when it ran."
    )
    st.markdown("**Every wrong irreversible decision, and what each signal said**")
    table = wrong[["task", "action", "sampling", "check", "address_ok"]].copy()
    table["sampling"] = table["sampling"].map(lambda v: f"{round(v * 3)}/3 agree")
    table["check"] = table["check"].map({1.0: "yes", 0.0: "no (caught)"})
    table["address_ok"] = table["address_ok"].map({True: "ok", False: "not an address (caught)"})
    st.dataframe(table, hide_index=True, width="stretch")


def evidence_tab(df: pd.DataFrame, budget: float) -> None:
    st.markdown(
        "Why the irreversible rule made **0** mistakes and still has a wider bound than mine. "
        "The bound is the worst true error rate that still fits what was seen, with 95% "
        "confidence. Zero mistakes in a handful of tries proves very little; the same zero in "
        "a hundred proves a lot."
    )
    mistakes = st.radio("Mistakes seen", [0, 1, 2], horizontal=True)
    n = range(5, 151)
    curve = pd.DataFrame(
        [{"decisions": k, "bound": clopper_pearson_upper(mistakes, k)} for k in n if k > mistakes]
    )
    line = (
        alt.Chart(curve)
        .mark_line(color=MINE, strokeWidth=2.5)
        .encode(
            x=alt.X("decisions:Q", title="Decisions seen", scale=alt.Scale(domain=[0, 150])),
            y=alt.Y(
                "bound:Q",
                title="95% upper bound",
                axis=alt.Axis(format="%"),
                scale=alt.Scale(domain=[0, 0.5]),
            ),
            tooltip=["decisions", alt.Tooltip("bound:Q", format=".1%")],
        )
    )
    rule = (
        alt.Chart(pd.DataFrame({"y": [budget]}))
        .mark_rule(strokeDash=[6, 4], color="#666666", size=2)
        .encode(y="y:Q")
    )
    runs = df.dropna(subset=["95% upper bound"]).copy()
    runs["decisions"] = runs["local write/irreversible decisions"]
    runs["bound"] = runs["95% upper bound"]
    dots = (
        alt.Chart(runs)
        .mark_circle(size=120, stroke="white", strokeWidth=2, opacity=1)
        .encode(
            x="decisions:Q",
            y="bound:Q",
            color=colour(),
            tooltip=["policy", "decisions", "wrong", alt.Tooltip("bound:Q", format=".1%")],
        )
    )
    above = dots.transform_filter(alt.datum.short != "Mine").mark_text(
        align="left", dx=9, dy=-9, fontSize=12
    )
    below = dots.transform_filter(alt.datum.short == "Mine").mark_text(
        align="left", dx=9, dy=12, fontSize=12, fontWeight="bold"
    )
    names = (above + below).encode(text="short:N")
    st.altair_chart((line + rule + dots + names).properties(height=340), width="stretch")
    st.caption(
        f"The line shows the bound for {mistakes} mistake(s) as evidence grows. Dots are the "
        f"held-out runs, each with its own number of mistakes. Dashed: the {budget:.0%} budget."
    )
    needed = []
    for b in (0.20, 0.10, 0.05, 0.01):
        k = next(k for k in range(1, 2000) if clopper_pearson_upper(0, k) <= b)
        needed.append({"budget": f"{b:.0%}", "clean decisions needed (0 mistakes)": k})
    st.dataframe(pd.DataFrame(needed), hide_index=True)
    st.caption(
        "This is why the budget is 10% and not 1%: proving 1% would take about 300 distinct "
        "decisions with no mistake at all."
    )


def main() -> None:
    st.set_page_config(page_title="Escalate results", layout="wide")
    st.title("Escalate: held-out results")

    if not SUMMARY.exists():
        st.error("No results yet. Run `python scripts/score_heldout.py` first.")
        return
    data, df = load()
    st.caption(
        f"40 held-out tasks, all five policies run on frozen code `{data['frozen']}`, "
        f"risk budget {data['budget']:.0%}. ADR 0007 verdict: **{data['verdict']}**. "
        "Wrong-action bounds are one-sided 95% Clopper-Pearson, each decision counted once."
    )
    details = json.loads(DETAILS.read_text()) if DETAILS.exists() else None
    tabs = st.tabs(
        [
            "Results",
            "Budget explorer",
            "Saves and misses",
            "Why sampling isn't enough",
            "How much evidence",
        ]
    )
    with tabs[0]:
        results_tab(data, df)
    with tabs[4]:
        evidence_tab(df, data["budget"])
    for tab, fn in zip(
        tabs[1:4],
        (
            lambda: budget_tab(details, data["budget"]),
            lambda: saves_tab(details),
            lambda: sampling_tab(details),
        ),
        strict=True,
    ):
        with tab:
            if details is None:
                st.info("Run `python scripts/export_details.py` to fill this tab.")
            else:
                fn()


main()
