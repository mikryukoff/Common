from tools.sync_rules import sync


def test_rule_trees_are_synchronized() -> None:
    assert not sync(check=True)
