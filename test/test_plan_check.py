"""Testy dla scripts/plan_check.py."""

import importlib.util
import io
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "plan_check.py"

spec = importlib.util.spec_from_file_location("scripts.plan_check", SCRIPT)
plan_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan_check)


def change(kind, after, actions=("create",), name="x", mode="managed"):
    return {
        "address": f"{kind}.{name}",
        "type": kind,
        "mode": mode,
        "change": {"actions": list(actions), "after": after},
    }


def plan(*changes):
    return {"format_version": "1.2", "resource_changes": list(changes)}


VM = "azurerm_linux_virtual_machine"


def test_allowed_resources_pass():
    ok = plan(
        change(VM, {"location": "West Europe", "size": "Standard_B1s"}),
        change("azurerm_monitor_activity_log_alert", {"location": "global"}),
    )
    assert plan_check.find_violations(ok) == []


@pytest.mark.parametrize(
    ("resource", "fragment"),
    [
        (change("azurerm_kubernetes_cluster", {}), "AKS"),
        (change("azurerm_virtual_network", {"location": "northeurope"}), "region"),
        (change(VM, {"size": "Standard_D2s_v3"}), "Standard_D2s_v3"),
        (change("azurerm_resource_group", {"location": "westeurope"}), "grupy"),
        (change("azurerm_resource_group", None, ("delete",)), "grupy"),
    ],
)
def test_single_violation(resource, fragment):
    violations = plan_check.find_violations(plan(resource))
    assert len(violations) == 1
    assert fragment in violations[0]


def test_second_vm_is_rejected_even_if_first_already_exists():
    two = plan(
        change(VM, {"size": "Standard_B1s"}, ("no-op",), name="a"),
        change(VM, {"size": "Standard_B1s"}, name="b"),
    )
    assert "limit 1" in plan_check.find_violations(two)[0]


def test_deleted_and_data_resources_are_ignored():
    ignored = plan(
        change("azurerm_nat_gateway", None, ("delete",)),
        change("azurerm_resource_group", {"location": "eastus"}, ("read",), mode="data"),
    )
    assert plan_check.find_violations(ignored) == []


def test_summarize_counts_replace_once():
    counts = plan_check.summarize(
        plan(change(VM, {}), change(VM, {}, ("delete", "create")), change(VM, {}, ("no-op",)))
    )
    assert counts == {"create": 1, "replace": 1}


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (json.dumps(plan()), 0),
        (json.dumps(plan(change("azurerm_bastion_host", {}))), 1),
        ("to nie json", 2),
        ("{}", 2),
    ],
)
def test_main_exit_codes(tmp_path, content, code):
    path = tmp_path / "plan.json"
    path.write_text(content, "utf-8")
    assert plan_check.main([str(path)]) == code


def test_main_output_for_clean_plan(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(plan())))
    assert plan_check.main(["-"]) == 0
    assert capsys.readouterr().out == (
        "create: 0, update: 0, replace: 0, delete: 0\nOK    plan zgodny z zasadami piaskownicy\n"
    )


def test_main_output_for_violation(monkeypatch, capsys):
    bad = plan(change("azurerm_bastion_host", {}))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(bad)))
    assert plan_check.main(["-"]) == 1
    summary, violation = capsys.readouterr().out.splitlines()
    assert summary == "create: 1, update: 0, replace: 0, delete: 0"
    assert violation.startswith("FAIL  azurerm_bastion_host.x: ")
    assert "Bastion" in violation


def test_main_reports_unreadable_plan_on_stderr(tmp_path, capsys):
    assert plan_check.main([str(tmp_path / "brak.json")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Nie mogę odczytać planu: ")


def test_summarize_counts_update_and_delete():
    counts = plan_check.summarize(
        plan(change(VM, {}, ("update",)), change(VM, None, ("delete",)), change(VM, {}, ("read",)))
    )
    assert counts == {"update": 1, "delete": 1}
