import pytest


def pytest_collection_modifyitems(config, items):
    for item in items:
        profiles = {"model", "cuda", "slow", "ui"} & {
            m.name for m in item.iter_markers()
        }
        if not profiles:
            item.add_marker(pytest.mark.offline)
        for name in sorted(profiles):
            if config.getoption(f"--with-{name}") is False:
                item.add_marker(
                    pytest.mark.skip(reason=f"perfil opcional, habilite --with-{name}")
                )


def pytest_addoption(parser):
    for name in ("model", "cuda", "ui", "slow"):
        parser.addoption(f"--with-{name}", action="store_true")
