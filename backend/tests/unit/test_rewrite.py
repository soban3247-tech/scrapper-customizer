import httpx
import pytest

from job_assistant.customizer import rewrite
from job_assistant.customizer.group_cv import CvDraft
from job_assistant.models import Job

BODY = """Summary
Built Python services.
Experience
Developer at Example
- Reduced latency by 35%.
Projects
Built AWS tools."""
CV = CvDraft(name="Candidate", skills="Python", body=BODY)
JOBS = [Job(title="Backend Engineer", company="Example", source="Fixture",
            description="Python AWS", apply_url="https://example.test")]


def run(monkeypatch, edits, verdicts=None, draft=CV):
    calls = []

    def complete(prompt, data, schema):
        calls.append(data)
        if schema is rewrite.Proposals:
            return schema.model_validate({"edits": edits})
        if verdicts is None:
            pytest.fail("Unexpected verification call")
        if isinstance(verdicts, Exception):
            raise verdicts
        return schema.model_validate({"verdicts": verdicts})

    monkeypatch.setattr(rewrite, "complete", complete)
    return rewrite.rewrite(draft, CV, JOBS, "Latency", ["Python"]), calls


def verdict(i, text, source):
    return {"id": i, "equivalent": True, "claims": [
        {"phrase": text, "quote": source, "supported": True},
    ]}


def test_both_sections_are_checked_and_scored_without_job_facts_in_audit(monkeypatch):
    summary = "Developed services in Python."
    bullet = "Reduced response latency by 35%."
    result, calls = run(monkeypatch, [{"id": 1, "text": summary}, {"id": 4, "text": bullet}], [
        verdict(1, summary, "Built Python services."),
        verdict(4, bullet, "Reduced latency by 35%."),
    ])
    assert result.body == BODY.replace("Built Python services.", summary).replace("Reduced latency", "Reduced response latency")
    assert result.changes[1].claims[0].quote == "Reduced latency by 35%."
    # Projects count toward coverage even though their facts cannot move into experience.
    assert result.scores[0].original == result.scores[0].edited == 80
    assert result.scores[0].after.keywords == 100
    assert [e["focus"] for e in calls[0]["entries"]] == [["Python"], ["Latency"]]
    assert "AWS" not in str(calls[0])
    assert "AWS" not in str(calls[1]) and "Candidate" not in str(calls)


@pytest.mark.parametrize("text", [
    "Cut latency by 35%.", "Reduced latency by 95%.", "Led latency reduction by 35%.", "Cut AWS latency by 35%.",
    "Reduced response latency by 35%.\nProjects", "Reduced latency by 35% at https://example.com",
])
def test_local_rejections(monkeypatch, text):
    result, _ = run(monkeypatch, [{"id": 4, "text": text}, {"id": 6, "text": "Changed project."}])
    assert result.body == BODY and not result.changes


@pytest.mark.parametrize("failure", ["partial", "other", "unsupported", "meaning", "timeout", "missing"])
def test_unverified_claims_never_enter_proposal(monkeypatch, failure):
    text = "Developed Python services for clients."
    check = verdict(1, text, "Built Python services.")
    if failure == "partial":
        check["claims"][0]["phrase"] = "Developed Python services"
    if failure == "other":
        check["claims"][0]["quote"] = "Reduced latency by 35%."
    if failure == "unsupported":
        check["claims"][0]["supported"] = False
    if failure == "meaning":
        check["equivalent"] = False
    audit = [] if failure == "missing" else [check]
    if failure == "timeout":
        audit = httpx.ReadTimeout("timeout")
    result, _ = run(monkeypatch, [{"id": 1, "text": text}], audit)
    assert result.body == BODY and not result.changes


def test_client_cannot_supply_its_own_evidence_or_move_bullets(monkeypatch):
    draft = CV.model_copy(update={"body": BODY.replace("Python", "AWS").replace("Example", "Other")})
    result, calls = run(monkeypatch, [], draft=draft)
    assert not calls and result.body == draft.body


def test_unscorable_jobs_and_linked_statements(monkeypatch):
    from job_assistant.resume.structure import ResumeLink

    linked = CV.model_copy(update={"links": [ResumeLink(label="Python", url="https://example.test")]})
    result, calls = run(monkeypatch, [], draft=linked)
    assert [item["id"] for item in calls[0]["entries"]] == [4]
    assert not result.changes
    job = JOBS[0].model_copy(update={"description": "Teamwork"})
    result = rewrite.rewrite(linked, CV, [job], "Backend", [])
    assert result.scores[0].original is None and result.scores[0].edited is None


def test_intention_cannot_become_a_result():
    source = "Supported teams with tools to improve team efficiency."
    assert not rewrite._safe(source, "Supported teams with tools that improved team efficiency.",
                             {}, set(), "experience")


def test_context_distinguishes_work_projects_and_unsupported_mentions():
    from job_assistant.matching.coverage import compare_skills

    before = "Skills\nPython AWS Python"
    after = "Experience\n- Built Python services.\nProjects\n- Deployed on AWS.\n- Used Python."
    score = compare_skills(JOBS, before, after, [])[0]
    assert score.original == 60 and score.edited == 95
    assert score.before.keywords == score.after.keywords == 100
    assert score.after.work == ["Python"] and score.after.projects == ["AWS"]
    negative = compare_skills(JOBS, before, "Experience\n- Never used AWS.\n- Learning Python.", [])[0]
    assert negative.edited == 0


def test_permutation_cannot_change_qualification_or_add_a_skill():
    patterns = {name: rewrite._skill_pattern(name) for name in ["Python", "AWS", "Docker"]}
    source = "Skilled in Docker, AWS, and Python."
    weights = rewrite.Counter(Python=3, AWS=1)
    assert rewrite._prioritize_skills(source, patterns, weights) == "Skilled in Python, AWS, and Docker."
    qualified = "Skilled in Docker, basic AWS, and Python."
    assert rewrite._prioritize_skills(qualified, patterns, weights) == qualified


def test_cache_scope_relevance_and_expiry(monkeypatch):
    calls = []
    clock = [0]
    monkeypatch.setattr(rewrite, "monotonic", lambda: clock[0])
    monkeypatch.setattr(rewrite, "_cache", rewrite.OrderedDict())

    def complete(prompt, data, schema):
        calls.append(data)
        text = "Developed Python services."
        if schema == rewrite.Proposals:
            assert [e["id"] for e in data["entries"]] == [1]
            return schema(edits=[rewrite.Edit(id=1, text=text)])
        return schema(verdicts=[verdict(1, text, "Built Python services.")])

    monkeypatch.setattr(rewrite, "complete", complete)

    def request(owner, stack="Backend"):
        return rewrite.rewrite(CV, CV, JOBS, stack, [], user_id=owner)

    first = request("a")
    assert first.sent_entries == 1 and len(first.changes) == 1
    again = request("a", "Backend + Cloud")
    assert again.body == first.body and again.cache_hits == 1 and len(calls) == 2
    assert request("b").sent_entries == 1 and len(calls) == 4
    clock[0] += 3601
    assert request("a").sent_entries == 1 and len(calls) == 6


def test_only_two_relevant_bullets_sent_and_failures_retry(monkeypatch):
    cv = CV.model_copy(update={"body": "Experience\nEngineer\n- Python work.\n- AWS work.\n- Built Python on AWS.\n- Unrelated."})
    calls = []
    monkeypatch.setattr(rewrite, "_cache", rewrite.OrderedDict())

    def complete(prompt, data, schema):
        calls.append(data)
        assert [e["id"] for e in data["entries"]] == [4, 2]
        if len(calls) == 1:
            raise httpx.ReadTimeout("timeout")
        return schema(edits=[])

    monkeypatch.setattr(rewrite, "complete", complete)
    for hits in [0, 0, 2]:
        result = rewrite.rewrite(cv, cv, JOBS, "Backend", [], user_id="a")
        assert result.body == cv.body and result.cache_hits == hits
    assert len(calls) == 2
