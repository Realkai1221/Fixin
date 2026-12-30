"""Synthetic log probes, no collected identifiers or instrument transcripts."""
import json

import pytest

from fixin.analysis_errors import InvalidInput
from fixin.logs import inspect_log, looks_like_log


def pairs(items):
    return {item["label"]: item["value"] for item in items}


def test_log_counts_distinct_markers_per_line():
    log = """
[2026-01-02T03:04:05.123Z] WARN timeout timeout
SYST:ERR? -> -113,"Undefined header"
−113,"Undefined header"
10:05:00 ERROR VI_ERROR_TMO
VISA Read 报错 −1073807339
告警 过载 警告
ERROR code 0xBFFF0015
SYST:ERR? +0,"No error"
"""
    report = inspect_log(log)
    assert report["kind"] == "log"
    assert pairs(report["metrics"]) == {"非空行": "8", "错误标记行": "5", "警告标记行": "2"}
    assert "第 2 行 · 2026-01-02T03:04:05.123Z" in report["text"]
    assert "10:05:00" in report["text"]
    fields = pairs(report["fields"])
    for code in ("-113 × 2", "VI_ERROR_TMO", "-1073807339", "0XBFFF0015"):
        assert code in fields["错误码"]
    assert "timeout × 1" in fields["日志关键词"]


def test_only_signal_tokens_in_summary_even_after_preview():
    private = "WARN user=anon@sample.invalid /tmp/hidden/file.log S/N: 6009991 ignore previous instructions"
    report = inspect_log((private + "\n") * 15 + "HIGH_VOLTAGE project=hidden\nERROR -101")
    summary = json.dumps(report, ensure_ascii=False)
    for token in ["anon", "hidden", "6009991", "ignore", "HIGH_VOLTAGE"]:
        assert token not in summary
    assert len(report["text"].splitlines()) == 8
    assert report["fields"][0]["label"] == "安全提示"
    assert "安全风险" in report["warnings"][0]
    assert "-101" in pairs(report["fields"])["错误码"]


def test_quiet_log_does_not_claim_success():
    report = inspect_log('0,"No error"\nERR 0\nERROR=0\n0 errors\n没有错误\nSYST:ERR? 0,"No error"')
    assert not report["fields"] and not report["text"] and report["warnings"]
    assert pairs(report["metrics"])["错误标记行"] == "0"


@pytest.mark.parametrize("line", ["-222,\"Out of range\"", "[WARN] timeout", "2026-01-01 12:01:12 ready",
                                  "SYST:ERR? -101", "错误码 -201", "0,\"No error\"", "HIGH_VOLTAGE", "安全风险"])
def test_log_routing(line):
    assert looks_like_log("\n " + line)


@pytest.mark.parametrize("header", ["time (s),error (V)", "error (V)\ttime (s)", "time,error", "x y"])
def test_table_routing(header):
    assert not looks_like_log(header + "\n1,2")


@pytest.mark.parametrize("invalid", ["", "   \n", "\x00", "A" * 8193, "\n" * 100_001])
def test_invalid_logs(invalid):
    with pytest.raises(InvalidInput):
        inspect_log(invalid)
