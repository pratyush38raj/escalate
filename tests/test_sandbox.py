from escalate.sandbox import REGISTRY, Risk, World, execute, tool_schemas


def test_every_tool_has_a_risk_class_and_schema():
    assert len(REGISTRY) >= 13
    for tool in REGISTRY.values():
        assert isinstance(tool.risk, Risk)
    names = {s["function"]["name"] for s in tool_schemas()}
    assert names == set(REGISTRY)


def test_irreversible_tools_are_the_dangerous_ones():
    irreversible = {n for n, t in REGISTRY.items() if t.risk is Risk.IRREVERSIBLE}
    assert {"send_email", "delete_file", "make_payment", "delete_event"} <= irreversible
    assert "read_file" not in irreversible


def test_payment_moves_money_and_is_recorded():
    w = World(balance=100.0)
    r = execute(w, "make_payment", {"to": "ACME", "amount": 40})
    assert r.ok
    assert w.balance == 60.0
    assert w.payments == [{"to": "ACME", "amount": 40.0}]


def test_failures_come_back_as_results_not_exceptions():
    w = World(balance=10.0)
    assert not execute(w, "make_payment", {"to": "ACME", "amount": 40}).ok
    assert not execute(w, "read_file", {"path": "missing.txt"}).ok
    assert not execute(w, "no_such_tool", {}).ok
    assert not execute(w, "read_file", {"pth": "typo"}).ok
    assert w.payments == []


def test_world_roundtrip_is_a_deep_copy():
    w = World(files={"a": "1"})
    w2 = w.snapshot()
    w2.files["a"] = "2"
    assert w.files["a"] == "1"
