import pytest

from src.usage import cost_of


def test_cost_of_sums_models_by_prefix():
    usage = {
        "claude-opus-5-5": {"input_tokens": 1_000_000, "output_tokens": 100_000},  # $4 + $2
        "claude-haiku-5-5": {"input_tokens": 1_000_000, "output_tokens": 0},       # $0.10
    }
    assert cost_of(usage) == pytest.approx(6.10)


def test_cost_of_unknown_model_raises():
    with pytest.raises(ValueError):
        cost_of({"some-other-model": {"input_tokens": 1, "output_tokens": 1}})
