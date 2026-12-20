from unittest.mock import Mock

import pytest
from common import recheck
from common.data import matrix_hash
from results.o19 import phases
from results.o20 import probe

import ruxcel


@pytest.mark.parametrize("count", [1, 1000, 1001, 2000])
def test_pending_before_last_commit(monkeypatch: pytest.MonkeyPatch, count: int) -> None:
    rows: list[list[object]] = [[1] for _ in range(count)]
    book = Mock()
    book.to_bytes.return_value = b""
    monkeypatch.setattr(ruxcel, "Workbook", Mock(new=Mock(return_value=book)))
    monkeypatch.setattr(phases, "read_verified", Mock(return_value=(rows, {})))
    monkeypatch.setattr(phases, "now", Mock(return_value=0))
    monkeypatch.setattr(phases, "rss_kib", lambda: book.commit.call_count)
    monkeypatch.setattr(phases, "peak_kib", Mock(return_value=0))
    monkeypatch.setattr(phases, "sha256", Mock(return_value="extension"))
    monkeypatch.setattr(recheck, "verify", Mock(return_value=("digest", "test")))
    result = phases.worker(
        {
            "rows": count,
            "mode": "chunks",
            "profile": "numbers",
            "input_sha256": matrix_hash(rows),
        }
    )
    assert result["pending_kib"] == (count - 1) // 1000
    assert result["committed_kib"] == (count + 999) // 1000


@pytest.mark.parametrize("k", [1, 2, 3, 4, 8, 1024])
def test_partition_covers_each_row(k: int) -> None:
    blocks = list(probe.partitions(1024, k))
    assert len(blocks) == k
    assert [row for start, end in blocks for row in range(start, end)] == list(range(1024))
    if 1024 % k == 0:
        assert all(end - start == 1024 // k for start, end in blocks)


@pytest.mark.parametrize("k", [-1, 0, 1025])
def test_partition_rejects_invalid_size(k: int) -> None:
    with pytest.raises(ValueError, match="partition count"):
        list(probe.partitions(1024, k))
