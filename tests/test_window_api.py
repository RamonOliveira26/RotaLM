from rotalm.core.windows import inspect_window


def test_aggregate():
    def sample():
        for i in range(10000):
            yield dict(
                layer=i % 2,
                step=i,
                token_pos=i // 2,
                phase="decode",
                experts=[0, 1],
                shared=[1],
                hits=[],
                transfers=[dict(event_id=str(i // 2))],
                request_id="private",
            )

    report = inspect_window(sample(), None, "decode", "shared", 9984, 96)
    assert (
        report.total == 10000 and report.transfers == 5000 and report.demands == 20000
    )
    assert len(report.items) == 16 and report.hits == 0 and "private" not in str(report)
    empty = inspect_window(sample(), 0, None, "hits", 0, 96)
    assert empty.total == 0 and empty.captured == 5000
    assert inspect_window(sample(), None, None, "waiting", 0, 96).captured == 0
