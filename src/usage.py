"""토큰 사용량 → 비용 계산과 요청 로그 (관측성).

- cost_of(): get_usage_metadata_callback() 결과를 달러로 환산
- log_request(): 요청 1건의 토큰/비용/지연시간/도구 호출을 logs/usage.jsonl 에 한 줄로 기록
"""
import json
import time

from src import config

# (입력, 출력) $/1M 토큰 — 2026-11 기준. 출력에는 thinking 토큰도 포함된다.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0),
          "claude-haiku-5-5": (0.10, 0.50)}
LOG_PATH = config.ROOT / "logs" / "usage.jsonl"


def cost_of(usage: dict) -> float:
    """{모델명: UsageMetadata} → 달러. 모델명은 응답에 찍힌 이름이라 접두사로 매칭한다."""
    total = 0.0
    for model, u in usage.items():
        price = next((v for k, v in PRICES.items() if model.startswith(k)), None)
        if price is None:
            raise ValueError(f"가격표에 없는 모델: {model}")
        total += u["input_tokens"] * price[0] / 1e6 + u["output_tokens"] * price[1] / 1e6
    return total


def summarize(usage: dict, started: float) -> dict:
    return {
        "input_tokens": sum(u["input_tokens"] for u in usage.values()),
        "output_tokens": sum(u["output_tokens"] for u in usage.values()),
        "cost_usd": round(cost_of(usage), 5),
        "latency_s": round(time.time() - started, 2),
    }


def log_request(**fields) -> None:
    LOG_PATH.parent.mkdir(exist_ok=True)
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **fields}
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
