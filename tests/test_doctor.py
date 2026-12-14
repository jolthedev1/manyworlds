"""Standalone readiness: .env loading and the doctor's verdicts."""
import os

from studio import config, doctor


def test_env_file_parsing_handles_comments_quotes_and_export():
    env = config.parse_env('# c\nexport A=1\nB="two words"\nC=3   # note\nD=\nnot a line\nE=\'x=y\'\n')
    assert env == {"A": "1", "B": "two words", "C": "3", "D": "", "E": "x=y"}


def test_env_file_never_overrides_what_is_already_set(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("STUDIO_T1=from_file\nSTUDIO_T2=from_file\n")
    monkeypatch.setenv("STUDIO_T1", "from_shell")
    monkeypatch.delenv("STUDIO_T2", raising=False)
    assert config.load_env(f) == ["STUDIO_T2"]
    assert os.environ["STUDIO_T1"] == "from_shell" and os.environ["STUDIO_T2"] == "from_file"
    monkeypatch.delenv("STUDIO_T2")


def test_proxy_placeholder_without_a_proxy_is_a_blocker(monkeypatch):
    monkeypatch.setenv("STUDIO_LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "proxy-injected")
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    c = next(c for c in doctor.check_models() if c.name.startswith("llm"))
    assert c.status == doctor.FAIL and ".env" in c.detail
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-real")
    assert next(c for c in doctor.check_models() if c.name.startswith("llm")).status == doctor.OK


def test_doctor_warns_about_unbounded_spend_and_stand_in_pictures(monkeypatch):
    monkeypatch.delenv("STUDIO_LLM_BUDGET_USD", raising=False)
    monkeypatch.delenv("STUDIO_IMAGE", raising=False)
    checks = {c.name: c for c in doctor.check_models() + doctor.check_pictures()}
    assert checks["llm cap per run"].status == doctor.WARN
    assert checks["image generator"].status == doctor.WARN and "fails QC" in checks["image generator"].detail


def test_doctor_exit_code_reflects_blockers(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "diagnose", lambda live=False: [doctor.Check("x", "y", doctor.FAIL, "broken", "fix it")])
    monkeypatch.setattr(doctor, "load_env", lambda: [])
    assert doctor.main([]) == 1 and "fix it" in capsys.readouterr().out
    monkeypatch.setattr(doctor, "diagnose", lambda live=False: [doctor.Check("x", "y", doctor.OK, "fine")])
    assert doctor.main([]) == 0


def test_doctor_warns_when_no_source_has_modern_footage(monkeypatch):
    monkeypatch.setenv("STUDIO_MEDIA_SOURCES", "nasa,archive")
    c = next(c for c in doctor.check_pictures() if c.name == "contemporary footage")
    assert c.status == doctor.WARN and "PIXABAY_API_KEY" in c.fix
    monkeypatch.setenv("STUDIO_MEDIA_SOURCES", "nasa,openverse")
    assert next(c for c in doctor.check_pictures() if c.name == "contemporary footage").status == doctor.OK
