"""Python 3.12 doctor/installer politikası; ağ ve gerçek pip kurulumu yoktur."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import deploy_check as D
from operations.doctor import local as doctor_local


def test_doctor_python_check_reports_mismatch(tmp_path, monkeypatch):
    (tmp_path / ".python-version").write_text("3.12\n", encoding="utf-8")
    rows = []
    context = SimpleNamespace(
        REPO_ROOT=tmp_path, OK="OK", WARN="WARN", FAIL="FAIL",
        satir=lambda level, title, detail="": rows.append((level, title, detail)),
    )
    monkeypatch.setattr(doctor_local, "sys", SimpleNamespace(
        version_info=SimpleNamespace(major=3, minor=11),
    ))

    doctor_local.kontrol_python_ortami(context)

    assert rows[0][0] == "WARN"
    assert "3.11" in rows[0][1] and "3.12" in rows[0][1]
    assert "canlı sürüm kanıtı" in rows[0][2]


def test_doctor_repo_facade_includes_python_check(monkeypatch):
    calls = []
    monkeypatch.setattr(D._doctor_local, "kontrol_repo", lambda _context: calls.append("repo"))
    monkeypatch.setattr(D._doctor_local, "kontrol_python_ortami", lambda _context: calls.append("python"))

    D.kontrol_repo()

    assert calls == ["repo", "python"]


def _installer_fixture(tmp_path):
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(Path(__file__).parents[1] / "scripts/install_deploy_dependencies.sh",
                root / "scripts/install_deploy_dependencies.sh")
    (root / "requirements-deploy.txt").write_text("", encoding="utf-8")
    current = f"{sys.version_info.major}.{sys.version_info.minor}"
    other = "3.12" if current != "3.12" else "3.11"
    (root / ".python-version").write_text(other + "\n", encoding="utf-8")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    pip_log = tmp_path / "pip.log"
    wrapper = fake_bin / "python"
    wrapper.write_text(
        "#!/usr/bin/env bash\n"
        "if [[ \"$1\" == \"-m\" && \"$2\" == \"pip\" ]]; then\n"
        "  printf 'pip\\n' >> \"$PIP_LOG\"\n"
        "  exit 0\n"
        "fi\n"
        f"exec {sys.executable} \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    env = os.environ.copy()
    for key in ("CI", "RENDER", "RENDER_SERVICE_ID", "FORMATION_BOT_STRICT_PYTHON"):
        env.pop(key, None)
    env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
    env["PIP_LOG"] = str(pip_log)
    return root, env, pip_log


def test_installer_strict_mode_blocks_mismatch_before_pip(tmp_path):
    root, env, pip_log = _installer_fixture(tmp_path)
    env["FORMATION_BOT_STRICT_PYTHON"] = "1"

    result = subprocess.run(
        ["bash", "scripts/install_deploy_dependencies.sh"], cwd=root, env=env,
        text=True, capture_output=True, check=False,
    )

    assert result.returncode != 0
    assert "Python sürümü uyumsuz" in result.stderr
    assert not pip_log.exists()


def test_installer_ci_environment_enables_strict_mode(tmp_path):
    root, env, pip_log = _installer_fixture(tmp_path)
    env["CI"] = "true"

    result = subprocess.run(
        ["bash", "scripts/install_deploy_dependencies.sh"], cwd=root, env=env,
        text=True, capture_output=True, check=False,
    )

    assert result.returncode != 0
    assert not pip_log.exists()


def test_installer_default_keeps_local_non_strict_flow(tmp_path):
    root, env, pip_log = _installer_fixture(tmp_path)
    env["FORMATION_BOT_STRICT_PYTHON"] = "0"

    result = subprocess.run(
        ["bash", "scripts/install_deploy_dependencies.sh"], cwd=root, env=env,
        text=True, capture_output=True, check=False,
    )

    assert result.returncode == 0, result.stderr
    assert pip_log.read_text(encoding="utf-8").count("pip") == 3
