import httpx
import pytest

from job_assistant.config import Settings
from job_assistant.customizer import tailoring
from job_assistant.customizer.group_cv import CvDraft
from job_assistant.models import Job


BODY = """Professional Summary
Built web interfaces. Developed Python services.
Experience
Developer at Example, 2024
- Built React pages.
- Reduced Python API latency by 35%.
Developer at Other, 2022
- Tested forms.
- Fixed bugs.
Education
BS Computer Science"""
JOBS = [
    Job(source="Example", title="Backend Developer", company="Example",
        apply_url="https://example.test", description="Python, Python, AWS"),
]


def draft():
    return CvDraft(name="Candidate", skills="Python", body=BODY)


def test_local_order_preserves_role_boundaries_and_missing_skills():
    result = tailoring.suggest(draft(), JOBS, False)
    assert len(result.changes) == 2
    assert result.body.startswith("Professional Summary\nDeveloped Python services.")
    assert "2024\n- Reduced Python API latency by 35%.\n- Built React pages." in result.body
    assert "2022\n- Tested forms.\n- Fixed bugs." in result.body
    assert "AWS" not in result.body


@pytest.mark.parametrize("output", [
    '{"order":[1,0,3,2,5,4]}',
    '{"order":[1,0,3,2,5,4],"extra":"Invented AWS experience"}',
    '{"order":[0,0,2,3,4,5]}',
    '{"order":[3,100]}',
])
def test_provider_output_is_constrained_to_existing_statements(monkeypatch, output):
    monkeypatch.setattr(tailoring, "get_settings", lambda: Settings(_env_file=None, ai_provider="openai", ai_api_key=None, openai_api_key="test"))

    def completion(url, **kwargs):
        assert "Candidate" not in kwargs["json"]["messages"][1]["content"]
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": output}}]})

    monkeypatch.setattr(httpx, "post", completion)
    result = tailoring.suggest(draft(), JOBS, True)
    assert "AWS" not in result.body
    assert "35%" in result.body
    if output == '{"order":[1,0,3,2,5,4]}':
        assert "2022\n- Fixed bugs.\n- Tested forms." in result.body
        assert result.message.startswith("AI ranked")
    else:
        assert "local suggestions" in result.message
        assert result.body == tailoring.suggest(draft(), JOBS, False).body


def test_wrapped_uppercase_continuation_stays_with_its_bullet():
    cv = draft()
    cv.body = "Experience\nEngineer\n- Built React pages.\n- Deployed Python on\nGoogle Cloud."
    result = tailoring.suggest(cv, JOBS, False)
    assert result.body == cv.body
    assert not result.changes


@pytest.mark.parametrize("answer", ['{"order":[1,0]}', '{"order":["invented"]}'])
def test_groq_json_mode_validates_response_locally(monkeypatch, answer):
    config = Settings(_env_file=None, ai_provider="groq", ai_api_key="gsk_test", ai_model="llama-3.3-70b-versatile")
    monkeypatch.setattr(tailoring, "get_settings", lambda: config)

    def completion(url, **kwargs):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer gsk_test"
        payload = kwargs["json"]
        assert payload["model"] == "llama-3.3-70b-versatile"
        assert payload["response_format"] == {"type": "json_object"}
        assert "store" not in payload
        assert "JSON Schema" in payload["messages"][0]["content"]
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": answer}}]})

    monkeypatch.setattr(httpx, "post", completion)
    if "invented" in answer:
        with pytest.raises(ValueError):
            tailoring.complete("Rank", {}, tailoring.Ranking)
    else:
        assert tailoring.complete("Rank", {}, tailoring.Ranking).order == [1, 0]


def test_groq_does_not_fall_back_to_openai_credentials():
    assert Settings(_env_file=None, ai_provider="groq", ai_api_key=None,
                    openai_api_key="test").provider_key is None
    assert Settings(_env_file=None, ai_provider="openai", ai_api_key="gsk_test").provider_key is None
