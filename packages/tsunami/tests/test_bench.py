import numba
import pytest

from tsunami import bench


def test_the_bench_times_every_stage_and_combination(
    capsys: pytest.CaptureFixture[str],
) -> None:
    threads = numba.get_num_threads()
    bench.main(
        [
            "--step",
            "6",
            "--minutes",
            "2",
            "--dtypes",
            "float64,float32",
            "--batches",
            "1,2",
            "--threads",
            "1",
            "--repeat",
            "1",
        ]
    )
    printed = capsys.readouterr().out
    for stage in ("okada:", "horizontal:", "kajiura:"):
        assert stage in printed, stage
    lines = [line for line in printed.splitlines() if line.startswith("propagate")]
    assert [line.split(":")[0] for line in lines] == [
        "propagate float64 batch 1 threads 1",
        "propagate float64 batch 2 threads 1",
        "propagate float32 batch 1 threads 1",
        "propagate float32 batch 2 threads 1",
    ]
    assert all("ms/step/source" in line for line in lines)
    assert numba.get_num_threads() == threads
