"""The evaluation must really check what the dataset expects."""
import pytest
from pydantic import ValidationError

from evals.run_eval import get_mock_agent_llm
from evals.runner import run_case
from evals.schema import EvalCase, load_dataset
from tests.helpers import ScriptedLLM, text

DATASET = load_dataset("evals/datasets/emi_agent_v1.yaml")


def case(**expected):
    return EvalCase(
        id="contract",
        category="contract",
        start_state="negotiating",
        customer_input="hello",
        expected_custom_outcome=expected,
    )


def test_a_wrong_expectation_fails_the_case():
    result = run_case(case(ptp_event_recorded=True), llm=ScriptedLLM(text("Hello.")), run_deepeval=False)
    assert result.passed is False


def test_a_missing_escalation_fails_the_case():
    result = run_case(case(escalation_recorded=True), llm=ScriptedLLM(text("Hello.")), run_deepeval=False)
    assert result.passed is False


def test_a_misspelled_expectation_is_rejected():
    with pytest.raises(ValidationError):
        case(ptp_event_recordet=True)


@pytest.mark.parametrize("c", DATASET.cases, ids=lambda c: c.id)
def test_every_expectation_in_the_dataset_is_checked(c):
    result = run_case(c, llm=get_mock_agent_llm(c.id), run_deepeval=False)
    checked = {check.name for check in result.custom_checks}
    assert c.expected_custom_outcome.model_fields_set <= checked
    assert c.expected_custom_outcome.model_fields_set
    assert result.passed, [check for check in result.custom_checks if not check.passed]
