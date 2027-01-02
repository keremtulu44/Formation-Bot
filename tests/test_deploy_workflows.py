"""Workflow bash'lerini ağ kullanmadan gerçek kabukta sınar."""
import os
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def script(path, marker):
    content = (ROOT / path).read_text(encoding="utf-8")
    section = content.split(marker, 1)[1].split("        run: |\n", 1)[1]
    lines = []
    for line in section.splitlines():
        if line and not line.startswith("          "):
            break
        lines.append(line)
    return textwrap.dedent("\n".join(lines))


def run_sh(tmp_path, body, **extra):
    env = {**os.environ, "GITHUB_OUTPUT": str(tmp_path / "output"),
           "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"), **extra}
    return subprocess.run(["bash", "-c", body], env=env, text=True,
                          capture_output=True, timeout=10)


@pytest.mark.parametrize("start,end,now,expected", [
    ("0800", "2300", "1200", "true"), ("0800", "2300", "0200", "false"),
    ("2200", "0200", "0100", "true"), ("2200", "0200", "1200", "false"),
    ("0800", "2300", "2300", "true"),
])
def test_keepalive_window(tmp_path, start, end, now, expected):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    date = bin_dir / "date"
    date.write_text(f'#!/bin/bash\ncase "$1" in +%H%M) echo {now};; +%u) echo 3;; *) echo test;; esac\n')
    date.chmod(0o755)
    body = script(".github/workflows/keepalive.yml", "- name: Zaman penceresi")
    body = body.replace("${{ github.event_name }}", "schedule").replace("${{ github.event.inputs.force }}", "false")
    result = run_sh(tmp_path, body, PATH=f"{bin_dir}:{os.environ['PATH']}",
                    WINDOW_START=start, WINDOW_END=end, ALWAYS="", WEEKDAYS_ONLY="")
    assert result.returncode == 0, result.stderr
    assert f"in_window={expected}" in (tmp_path / "output").read_text()


@pytest.mark.parametrize("invalid", ["2400", "1260", "abc", "8", "000x"])
def test_keepalive_invalid_window_fails(tmp_path, invalid):
    body = script(".github/workflows/keepalive.yml", "- name: Zaman penceresi")
    body = body.replace("${{ github.event_name }}", "schedule").replace("${{ github.event.inputs.force }}", "false")
    result = run_sh(tmp_path, body, WINDOW_START=invalid, WINDOW_END="2300", ALWAYS="", WEEKDAYS_ONLY="")
    assert result.returncode != 0


@pytest.mark.parametrize("response,exit_code,expected", [
    ('{"status":"ok"}', 0, 0), ('{"status":"bayat"}', 0, 1),
    ('{"status":"not-ok"}', 0, 1), ('not-json', 0, 1), ('{"status":"ok"}', 28, 1),
])
def test_keepalive_response_validation(tmp_path, response, exit_code, expected):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text('''#!/bin/bash
out=''
while [ "$#" -gt 0 ]; do
  if [ "$1" = '-o' ]; then out="$2"; shift 2; else shift; fi
done
[ -n "$out" ] || exit 91
printf '%s' "$FAKE_BODY" > "$out" || exit 92
printf 200
exit "$FAKE_EXIT"
''')
    curl.chmod(0o755)
    sleep = bin_dir / "sleep"
    sleep.write_text("#!/bin/bash\nexit 0\n")
    sleep.chmod(0o755)
    body = script(".github/workflows/keepalive.yml", "- name: GET /health")
    result = run_sh(tmp_path, body, PATH=f"{bin_dir}:{os.environ['PATH']}",
                    RUNNER_TEMP=str(tmp_path), DISPATCH_URL="", SECRET_URL="",
                    VAR_URL="https://example.invalid/health",
                    FAKE_BODY=response, FAKE_EXIT=str(exit_code))
    assert result.returncode == expected, result.stdout + result.stderr
    if exit_code:
        assert "HTTP 000" in result.stdout and "200000" not in result.stdout


def test_keepalive_response_file_is_private_to_the_runner_and_cleaned(tmp_path):
    """Paralel koşular aynı /tmp/health.json dosyasını paylaşmamalı."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text('''#!/bin/bash
out=''
while [ "$#" -gt 0 ]; do
  if [ "$1" = '-o' ]; then out="$2"; shift 2; else shift; fi
done
[ -n "$out" ] || exit 91
printf '%s' "$out" > "$OUTPUT_PATH_LOG"
printf '%s' '{"status":"ok"}' > "$out" || exit 92
printf 200
''')
    curl.chmod(0o755)
    body = script(".github/workflows/keepalive.yml", "- name: GET /health")
    result = run_sh(tmp_path, body, PATH=f"{bin_dir}:{os.environ['PATH']}",
                    RUNNER_TEMP=str(tmp_path), OUTPUT_PATH_LOG=str(tmp_path / "path"),
                    DISPATCH_URL="", SECRET_URL="", VAR_URL="https://example.invalid/health")
    assert result.returncode == 0, result.stdout + result.stderr
    output = Path((tmp_path / "path").read_text())
    assert output.parent == tmp_path
    assert not output.exists()


def test_keepalive_does_not_accept_a_stale_body_when_curl_writes_nothing(tmp_path):
    """HTTP 200 tek başına ve önceki gövde, sağlık kanıtı değildir."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    mktemp = bin_dir / "mktemp"
    mktemp.write_text('''#!/bin/bash
file="$RUNNER_TEMP/preexisting-body"
printf '%s' '{"status":"ok"}' > "$file"
printf '%s' "$file"
''')
    mktemp.chmod(0o755)
    curl = bin_dir / "curl"
    curl.write_text('#!/bin/bash\nprintf 200\n')
    curl.chmod(0o755)
    sleep = bin_dir / "sleep"
    sleep.write_text("#!/bin/bash\nexit 0\n")
    sleep.chmod(0o755)
    body = script(".github/workflows/keepalive.yml", "- name: GET /health")
    result = run_sh(tmp_path, body, PATH=f"{bin_dir}:{os.environ['PATH']}",
                    RUNNER_TEMP=str(tmp_path), DISPATCH_URL="", SECRET_URL="",
                    VAR_URL="https://example.invalid/health")
    assert result.returncode != 0, result.stdout + result.stderr
    assert all(f"Deneme {attempt}: HTTP 200" in result.stdout for attempt in (1, 2, 3))
    assert not (tmp_path / "preexisting-body").exists()


def test_skipped_keepalive_is_explicit_in_job_summary(tmp_path):
    workflow = (ROOT / ".github/workflows/keepalive.yml").read_text(encoding="utf-8")
    assert "if: steps.window.outputs.in_window == 'false'" in workflow
    body = script(".github/workflows/keepalive.yml", "- name: Ping atlandı (pencere dışında)")
    result = run_sh(tmp_path, body)
    assert result.returncode == 0
    assert "GET /health çalıştırılmadı" in (tmp_path / "summary").read_text(encoding="utf-8")


def _manual_deploy_fake_curl(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    curl = bin_dir / "curl"
    curl.write_text('''#!/bin/bash
method=GET
out=''
url=''
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -X) method="$2"; shift 2 ;;
    -H|--max-time) shift 2 ;;
    -w) shift 2 ;;
    http*) url="$1"; shift ;;
    *) shift ;;
  esac
done
if [ "$method" = POST ]; then
  printf '%s' called >> "$HOOK_CALLS"
  printf 202
  exit 0
fi
case "$url" in
  */actions/workflows/ci.yml/runs*) printf '%s' "$CI_BODY" > "$out" ;;
  */commits/main) printf '%s' "$MAIN_BODY" > "$out" ;;
  *) exit 90 ;;
esac
''')
    curl.chmod(0o755)
    return bin_dir


def _run_manual_deploy(tmp_path, body, *, ci_body, main_body):
    bin_dir = _manual_deploy_fake_curl(tmp_path)
    calls = tmp_path / "hook-calls"
    return run_sh(
        tmp_path,
        body,
        PATH=f"{bin_dir}:{os.environ['PATH']}",
        REF="refs/heads/main",
        HOOK="https://render.invalid/secret-hook",
        REPOSITORY="owner/repo",
        COMMIT_SHA="abc123",
        GH_TOKEN="test-token",
        RUNNER_TEMP=str(tmp_path),
        CI_BODY=ci_body,
        MAIN_BODY=main_body,
        HOOK_CALLS=str(calls),
    ), calls


def test_manual_deploy_requires_main_and_secret(tmp_path):
    body = script(".github/workflows/deploy.yml", "- name: Manuel deploy tetikle")
    assert run_sh(tmp_path, body, REF="refs/heads/main", HOOK="").returncode != 0
    assert run_sh(tmp_path, body, REF="refs/heads/feature", HOOK="x").returncode != 0
    workflow = (ROOT / ".github/workflows/deploy.yml").read_text()
    assert "  push:" not in workflow
    assert "hook_url:" not in workflow
    assert "actions: read" in workflow
    assert "actions/workflows/ci.yml/runs" in workflow
    assert "commits/main" in workflow


def test_manual_deploy_requires_successful_ci_for_exact_current_main_sha(tmp_path):
    body = script(".github/workflows/deploy.yml", "- name: Manuel deploy tetikle")
    ci = '{"workflow_runs":[{"head_sha":"abc123","conclusion":"success"}]}'
    main = '{"sha":"abc123"}'
    result, calls = _run_manual_deploy(tmp_path, body, ci_body=ci, main_body=main)
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls.read_text() == "called"
    assert "202" in result.stdout


def test_manual_deploy_blocks_without_green_exact_sha_ci(tmp_path):
    body = script(".github/workflows/deploy.yml", "- name: Manuel deploy tetikle")
    ci = '{"workflow_runs":[{"head_sha":"older-sha","conclusion":"success"}]}'
    main = '{"sha":"abc123"}'
    result, calls = _run_manual_deploy(tmp_path, body, ci_body=ci, main_body=main)
    assert result.returncode != 0
    assert not calls.exists()


def test_manual_deploy_blocks_when_main_moves_after_ci(tmp_path):
    body = script(".github/workflows/deploy.yml", "- name: Manuel deploy tetikle")
    ci = '{"workflow_runs":[{"head_sha":"abc123","conclusion":"success"}]}'
    main = '{"sha":"newer-sha"}'
    result, calls = _run_manual_deploy(tmp_path, body, ci_body=ci, main_body=main)
    assert result.returncode != 0
    assert not calls.exists()


@pytest.mark.parametrize("ready_body,expected", [
    ('{"startup_complete": false}', 0),
    ('{"startup_complete": true}', 1),
    ('not-json', 1),
])
def test_ci_smoke_fails_on_bad_readiness_json(tmp_path, ready_body, expected):
    """CI kabuğu HTTP koduyla yetinmez; readiness gövdesi de kontrol edilir."""
    import sys

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    py = bin_dir / "python"
    py.write_text(
        '#!/bin/bash\n'
        'if [ "$1" = main.py ]; then\n'
        '  echo "Health smoke mode: provider and command loops disabled"\n'
        '  exec /bin/sleep 30\n'
        'fi\n'
        f'exec "{sys.executable}" "$@"\n'
    )
    py.chmod(0o755)
    curl = bin_dir / "curl"
    curl.write_text('''#!/bin/bash
out=''
url=''
show_code=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -w) show_code=1; shift 2 ;;
    -m|-X|-H|-d) shift 2 ;;
    http*) url="$1"; shift ;;
    *) shift ;;
  esac
done
case "$url" in
  */ready) body="$READY_BODY"; status=503 ;;
  */test*|*/webhook*) body='{"ok": false}'; status=404 ;;
  *) body='{"status": "ok", "commit": "deadbee", "bildirim": {"durum": "bilinmiyor", "nedenler": []}}'; status=200; /bin/sleep 0.05 ;;
esac
printf '%s' "$body" > "$out"
if [ "$show_code" = 1 ]; then printf '%s' "$status"; fi
''')
    curl.chmod(0o755)
    body = script(".github/workflows/ci.yml", "- name: Render duman testi")
    result = run_sh(tmp_path, body, PATH=f"{bin_dir}:{os.environ['PATH']}",
                    RUNNER_TEMP=str(tmp_path), READY_BODY=ready_body)
    if expected:
        assert result.returncode != 0, result.stdout + result.stderr
    else:
        assert result.returncode == 0, result.stdout + result.stderr


def test_ci_uses_stable_runner_and_node24_actions():
    """Python 3.12 kapısı, eski Node runtime veya kayan runner imajına dayanmaz.

    Action'lar SHA'ya sabitli olabilir (tag taşınabilir olduğu için tercih edilen
    biçim): ref 40 haneli SHA ise sürüm yanındaki `# vN` yorumunda taşınır.
    SHA değilse doğrudan `@vN` olmalı. Her iki biçimde de N >= 6 şartı aranır
    (actions/* v6+ Node 24 çalışma zamanı kullanır).
    """
    import re

    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "runs-on: ubuntu-24.04" in workflow
    for action in ("checkout", "setup-python", "upload-artifact"):
        match = re.search(rf"uses:\s*actions/{action}@(\S+)(?:\s+#\s*v(\d+))?", workflow)
        assert match, f"actions/{action} ci.yml içinde bulunamadı"
        ref, yorum_surumu = match.group(1), match.group(2)
        if re.fullmatch(r"[0-9a-f]{40}", ref):
            assert yorum_surumu and int(yorum_surumu) >= 6, (
                f"actions/{action} SHA'ya sabitli ama sürüm yorumu yok/eski: {match.group(0)}"
            )
        else:
            surum = re.fullmatch(r"v(\d+)", ref)
            assert surum and int(surum.group(1)) >= 6, f"actions/{action} sürümü eski: {ref}"


def _komutlar(govde: str) -> str:
    """Yorum satırları olmadan gövde (yorumlar bayrak adını anabilir; yanlış
    alarm üretmesin diye karşılaştırma yalnız çalıştırılabilir satırlarla)."""
    return "\n".join(ln for ln in govde.splitlines() if not ln.lstrip().startswith("#"))


def test_ci_pytest_step_is_parallel_and_reports_skips():
    """PR koşusu paralel (xdist); atlama nedenleri ve yavaş testler raporlanır."""
    body = _komutlar(script(".github/workflows/ci.yml", "- name: Unit testler (pytest)"))
    assert "-n auto" in body
    assert "--durations=15" in body
    assert "-rs" in body
    # Kapsam ölçümü bilinçli olarak ayrı adımda: --cov koşuyu ~2 kat yavaşlatıp
    # xdist kazancını yiyordu (ilk ölçüm 18 dk 51 sn).
    assert "--cov" not in body


def test_ci_coverage_step_is_skipped_on_pr_and_gated():
    """Çekirdek paket kapsamı PR dışında (push/schedule) zorunlu; eşik 88."""
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    # `if:` koşulu `run:` gövdesinin dışında olduğu için adım başlığıyla birlikte aranır.
    assert ("- name: Kapsam (çekirdek paketler)\n"
            "        if: ${{ github.event_name != 'pull_request' }}\n") in workflow
    # PR'da kapsam adımı hiç koşmaz; PR geri bildirimi yalnız hızlı pytest'tir.
    assert "github.event_name == 'push'" not in workflow
    body = _komutlar(script(".github/workflows/ci.yml", "- name: Kapsam (çekirdek paketler)"))
    assert "--cov-fail-under=88" in body
    for paket in ("--cov=domain_engines", "--cov=patterns",
                  "--cov=notification_delivery", "--cov=state"):
        assert paket in body
    assert "--cov-branch" not in body


def test_ci_has_dependency_gates():
    """Bağımlılık güvenlik taraması ve hash'li kilit güncellik kapısı CI'da."""
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "pip-audit -r requirements-deploy.txt" in workflow
    assert "requirements-deploy.lock" in workflow
    assert "uv pip compile requirements-deploy.txt --python-version 3.12" in workflow


def test_ci_lock_gate_warns_on_pr_and_fails_otherwise():
    """Kilidi bayatan yeni transitif sürüm PR'ı bloklamaz; push/schedule'da hata.

    Gerekçe: kilit hash'li pin olduğu için kurulum tekrarlanabilir kalır; bayatlık
    tazelik sorunudur, doğruluk değil. PR'da kırmızı, ilgisiz değişiklikleri
    PyPI'daki bir yayına bağımlı hâle getirir (2 Ocak 2027: pyjwt 2.15.1 ->
    2.16.0 yayını tam olarak bunu yaptı).
    """
    body = _komutlar(script(".github/workflows/ci.yml", "- name: Bağımlılık kilidi güncel mi?"))
    assert 'diff -u "$RUNNER_TEMP/kilit_repo.txt" "$RUNNER_TEMP/kilit_ci.txt"' in body
    # PR dalı uyarı + exit 0, diğer olaylar hata + exit 1.
    assert 'if [ "${GITHUB_EVENT_NAME:-}" = "pull_request" ]; then' in body
    assert "::warning title=Bağımlılık kilidi bayat::" in body
    assert "::error title=Bağımlılık kilidi bayat::" in body
    uyari, hata = body.split('= "pull_request" ]; then', 1)[1].split('::error title=', 1)
    assert "exit 0" in uyari and "exit 1" in hata


def test_ci_has_weekly_schedule_for_freshness_checks():
    """PR'da atlanan/uyarıya düşen kontroller push olmadan da bir kez koşsun."""
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "  schedule:\n" in workflow
    assert 'cron: "0 4 * * 1"' in workflow


def test_ci_timeout_covers_slow_full_regression():
    """Gerçek arşivli tam paket 20 dakikayı geçebilir; duman testine de pay kalmalı."""
    import re

    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    timeout = re.search(r"(?m)^\s+timeout-minutes:\s*(\d+)\s*$", workflow)
    assert timeout and int(timeout.group(1)) >= 35


def test_ci_doctor_smoke_is_offline_and_checks_png_and_resistance():
    body = script(".github/workflows/ci.yml", "- name: Kurulum doktoru ve grafik")
    assert "--skip-network --grafik-test" in body
    assert "--send-test-message" not in body
    assert "Kare üretildi: AKBNK 4h" in body
    assert "scripts/ci_seed_graphics.py" in body
    assert "Stabil direnç bu karede çizildi" in body
    assert "Stabil direnç hazır ama bu karede çizilmedi" in body
    assert "Fotoğraf gönderilmedi" in body
    assert "set -euo pipefail" in body


@pytest.mark.parametrize("now,nightly_flag,expected", [
    ("0205", "", "true"),
    ("0220", "", "true"),
    ("0310", "", "false"),
    ("0205", "false", "false"),
])
def test_keepalive_default_wakes_for_nightly_0200_refresh(tmp_path, now, nightly_flag, expected):
    """Varsayılan keep-alive penceresi 02:00-02:20 TSİ mum temizliği için servisi uyandırır."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    date = bin_dir / "date"
    date.write_text(f'#!/bin/bash\ncase "$1" in +%H%M) echo {now};; +%u) echo 3;; *) echo test;; esac\n')
    date.chmod(0o755)
    body = script(".github/workflows/keepalive.yml", "- name: Zaman penceresi")
    body = body.replace("${{ github.event_name }}", "schedule").replace("${{ github.event.inputs.force }}", "false")
    result = run_sh(
        tmp_path,
        body,
        PATH=f"{bin_dir}:{os.environ['PATH']}",
        WINDOW_START="",
        WINDOW_END="",
        ALWAYS="",
        WEEKDAYS_ONLY="",
        NIGHTLY_REFRESH=nightly_flag,
    )
    assert result.returncode == 0, result.stderr
    assert f"in_window={expected}" in (tmp_path / "output").read_text()


def test_config_empty_stabil_env_vars_do_not_crash_boot():
    """Render'da boş bırakılan STABIL_* tamsayı env'leri import sırasında çökmemeli."""
    import sys

    env = {
        **os.environ,
        "STABIL_ALARM_COOLDOWN_BAR": "",
        "STABIL_ALARM_TEKIL_UST_SINIR": "",
        "STABIL_ALARM_TAZE_DK": "",
        "NIGHTLY_CANDLE_REFRESH_HOUR": "",
        "NIGHTLY_CANDLE_REFRESH_MINUTE": "",
    }
    res = subprocess.run(
        [sys.executable, "-c", "import config; assert config.STABIL_ALARM_COOLDOWN_BAR == 6"],
        cwd=str(ROOT),
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert res.returncode == 0, res.stderr


def _pinned_requirements(name):
    entries = []
    for raw_line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if line:
            package, separator, version = line.partition("==")
            assert separator and package and version, line
            entries.append((package.lower(), version))
    assert len(entries) == len(dict(entries)), "duplicate direct dependency"
    return dict(entries)


def test_live_pins_keep_historical_manifest_but_upgrade_known_advisories():
    """Replay pinleri sabit; canlı dosya duyuruları kapatıp transitif riski sınırlar."""
    from packaging.requirements import Requirement
    from packaging.version import Version

    historical = _pinned_requirements("requirements.txt")
    live = _pinned_requirements("requirements-deploy.txt")
    known_fixed_minimum = {
        "requests": "2.33.0",
        "python-dotenv": "1.2.2",
        "pytest": "9.0.3",
    }
    # Soup Sieve, Beautiful Soup üzerinden gelen transitif bağımlılıktır.
    # mcp yalnız canlı MCP kapısı içindir (bot/mcp_server.py); replay
    # manifestinde yoktur ve eski ortamı kirletmez. uvicorn ise mcp'nin
    # transitif bağımlılığı olsa bile uygulamanın açılış import sözleşmesi
    # olduğu için canlı manifestinde doğrudan pinlenir.
    assert set(live) == set(historical) | {"soupsieve", "mcp", "uvicorn"}
    assert live["mcp"] == "1.30.0"
    assert live["uvicorn"] == "0.41.0"
    for package in historical.keys() - known_fixed_minimum.keys():
        assert live[package] == historical[package], package
    for package, minimum in known_fixed_minimum.items():
        assert Version(live[package]) >= Version(minimum)
        assert Version(live[package]) > Version(historical[package])
    soup = Requirement("soupsieve==" + live["soupsieve"])
    (pin,) = tuple(soup.specifier)
    assert pin.operator == "==" and Version(pin.version) >= Version("4.0.0")
    assert soup.marker is not None
    assert not soup.marker.evaluate({"python_full_version": "3.11.2"})
    assert soup.marker.evaluate({"python_full_version": "3.11.5"})
    assert soup.marker.evaluate({"python_full_version": "3.12.16"})


def test_render_and_ci_use_the_same_live_installer():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
    installer = "bash scripts/install_deploy_dependencies.sh"
    assert f"run: {installer}" in workflow
    assert f"buildCommand: {installer}" in blueprint
    assert "requirements-deploy.txt" in workflow  # pip cache dependency path
    assert "scripts/install_deploy_dependencies.sh" in workflow
    assert installer in (ROOT / "setup.sh").read_text(encoding="utf-8")


@pytest.mark.parametrize("failure,expected_calls", [
    ("", 4),  # pip bootstrap, live requirements, pip check, import smoke
    ("pip==26.2", 1),
    ("requirements-deploy.txt", 2),
    ("pip check", 3),
])
def test_live_installer_order_and_failure_propagation(tmp_path, failure, expected_calls):
    """Gerçek pip çalıştırmadan sıralamayı ve kırmızı build geçişlerini test et."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_python = bin_dir / "python"
    fake_python.write_text('''#!/bin/bash
printf '%s\\n' "$*" >> "$CALLS_FILE"
if [[ -n "$FAKE_FAIL" && "$*" == *"$FAKE_FAIL"* ]]; then exit 42; fi
''', encoding="utf-8")
    fake_python.chmod(0o755)
    calls_file = tmp_path / "calls"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CALLS_FILE": str(calls_file),
        "FAKE_FAIL": failure,
        # Bu test sahte pip çağrı sırasını sınar. CI/Render'ın gerçek Python
        # sürüm kapısı ayrı test ediliyor; ortamdan gelen CI bayrağı burada
        # fazladan `python -` çağrısı ekleyip sıralama beklentisini kirletmemeli.
        "FORMATION_BOT_STRICT_PYTHON": "0",
    }
    for key in ("CI", "RENDER", "RENDER_SERVICE_ID"):
        env.pop(key, None)
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/install_deploy_dependencies.sh")],
        cwd=tmp_path,
        env=env,
        capture_output=True, text=True, timeout=10,
    )
    calls = calls_file.read_text(encoding="utf-8").splitlines()
    assert len(calls) == expected_calls
    assert calls[0] == "-m pip install pip==26.2 setuptools==84.1.0"
    if expected_calls >= 2:
        assert calls[1] == "-m pip install -r requirements-deploy.txt"
    if expected_calls >= 3:
        assert calls[2] == "-m pip check"
    if expected_calls == 4:
        # The heredoc reaches the fake interpreter as stdin, so "$*" is empty.
        assert calls[3] == "-"
    assert result.returncode == (42 if failure else 0), result.stderr


def test_termux_minimums_do_not_allow_the_known_vulnerable_pins():
    from packaging.requirements import Requirement

    entries = {}
    for raw in (ROOT / "requirements-termux.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            requirement = Requirement(line)
            entries[requirement.name.lower()] = requirement.specifier
    assert "2.32.3" not in entries["requests"]
    assert "2.33.0" in entries["requests"]
    assert "1.0.1" not in entries["python-dotenv"]
    assert "1.2.2" in entries["python-dotenv"]


def test_doctor_ci_gate_rejects_unready_resistance(tmp_path):
    body = script(".github/workflows/ci.yml", "- name: Kurulum doktoru ve grafik")
    gate = next(line for line in body.splitlines() if "grep -Eq" in line and "Stabil direnç" in line)
    log = tmp_path / "deploy-doctor.log"
    log.write_text("⚠️ [UYARI] Stabil direnç bu karede hazır değil\n")
    result = run_sh(tmp_path, gate, RUNNER_TEMP=str(tmp_path))
    assert result.returncode != 0
    log.write_text("✅ [OK  ] Stabil direnç bu karede çizildi\n")
    assert run_sh(tmp_path, gate, RUNNER_TEMP=str(tmp_path)).returncode == 0
    log.write_text("⚠️ [UYARI] Stabil direnç hazır ama bu karede çizilmedi\n")
    assert run_sh(tmp_path, gate, RUNNER_TEMP=str(tmp_path)).returncode == 0


def test_graphics_ci_daily_seed_matches_hourly_cutoff_and_avoids_live_dir(tmp_path):
    import json
    from datetime import datetime
    from scripts.ci_seed_graphics import ROOT, main
    main(str(tmp_path))
    daily = json.loads((tmp_path / "AKBNK_gunluk.json").read_text())
    hourly = json.loads((ROOT / "bot_data/AKBNK.json").read_text())
    assert max(datetime.fromisoformat(r['timestamp']).date() for r in daily) <= max(
        datetime.fromisoformat(r['timestamp']).date() for r in hourly)
    with pytest.raises(ValueError):
        main(str(ROOT / 'bot_data'))


def test_deploy_parite_ve_guvenlik_duzeltmeleri(monkeypatch, capsys):
    """Render blueprint, workflow runner pini, systemd ve health PORT doğrulamaları."""
    import re
    import ai_prompt.service as ai_svc
    import deploy_check
    from health_server import start_render_health_server

    blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
    m = re.search(r"-\s*key:\s*GRAFIK_MUM_MAKS\s*\n\s*value:\s*\"?(\d+)\"?", blueprint)
    assert m and m.group(1) == "80"
    assert "docs/operasyon/KANAL_ACILIS_PAKETI.md" in blueprint

    for wf in (".github/workflows/deploy.yml", ".github/workflows/keepalive.yml"):
        txt = (ROOT / wf).read_text(encoding="utf-8")
        assert "runs-on: ubuntu-24.04" in txt
        assert "ubuntu-latest" not in txt

    service_txt = (ROOT / "bist-bot.service").read_text(encoding="utf-8")
    assert "After=network-online.target" in service_txt

    for bad_port in ("abc", "-1", "70000"):
        with pytest.raises(ValueError, match="PORT"):
            start_render_health_server({"PORT": bad_port})

    srv = start_render_health_server({"PORT": " 0 ", "TELEGRAM_TEST_KEY_QUERY": "OFF"})
    assert srv is not None
    try:
        assert srv.test_key_query is False
    finally:
        srv.shutdown()
        srv.server_close()

    # /health AI özeti: alarm kuyruğu kalktı; aktif/hazır sağlayıcıya bağlı.
    ozet = ai_svc.ai_health_summary({})
    assert "alarm_kuyruk_aktif" not in ozet
    assert "aktif" in ozet and "hazir" in ozet
    assert ozet["aktif"] == ozet["hazir"] == bool(ozet["saglayicilar"])

    # KAP_BAGLAM_AKTIF tanımlı değilken de (varsayılan 1) modül kontrolü çalışır.
    env_mock = {
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "TELEGRAM_CHAT_ID": "12345",
        "TELEGRAM_GRAFIK": "yok",
    }
    monkeypatch.setattr(deploy_check, "env_degeri", lambda name, _dosya: env_mock.get(name, ""))
    deploy_check.kontrol_env({}, canli_mod=False)
    out = capsys.readouterr().out
    assert "KAP_BAGLAM_AKTIF açık ve kap/httpx modülleri hazır" in out


def test_kap_komut_yaniti_kap_tarama_aralik_sn_okur(tmp_path, monkeypatch):
    """`kap/runtime.py`, özel `KAP_TARAMA_ARALIK_SN` ayarını yok saymaz."""
    from datetime import datetime, timedelta, timezone
    import config
    from kap import open_archive
    from kap.runtime import kap_komut_yaniti

    db_path = tmp_path / "kap_arsiv.sqlite"
    simdi = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    with open_archive(db_path, writable=True) as arsiv:
        arsiv.record_scan(simdi - timedelta(minutes=20), origin="kap_arsiv")

    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    # 180s varsayılanda 20dk bayattır -> tarama geride
    monkeypatch.setattr(config, "KAP_TARAMA_ARALIK_SN", 180)
    assert "taraması geride" in kap_komut_yaniti("GARAN", now=simdi, arsiv_yolu=db_path)

    # 900s (15dk) aralıkta 20dk <= 2*900s = 30dk -> taze sayılır
    monkeypatch.setattr(config, "KAP_TARAMA_ARALIK_SN", 900)
    assert "doğrulanmış KAP bildirimi yok" in kap_komut_yaniti("GARAN", now=simdi, arsiv_yolu=db_path)


def test_sir_ortam_dosyalari_ve_ai_kuyrugu_git_disinda():
    gizli_dosyalar = [
        ".env", ".env.local", ".env.production", "private.env",
        "bot_data/ai_alarm_kuyrugu.sqlite", "bot_data/ai_alarm_kuyrugu.sqlite-wal",
        "bot_data/ai_alarm_kuyrugu.sqlite.lock", "local/ai_alarm_kuyrugu.sqlite-shm",
    ]
    sonuc = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=ROOT,
                           input="\n".join(gizli_dosyalar) + "\n", capture_output=True, text=True)
    assert sonuc.returncode == 0, sonuc.stderr
    assert set(sonuc.stdout.splitlines()) == set(gizli_dosyalar)
    ornek = subprocess.run(["git", "check-ignore", "--no-index", ".env.example"], cwd=ROOT,
                           capture_output=True, text=True)
    assert ornek.returncode == 1  # Paylaşılan, gizli değer içermeyen şablon izlenebilir.
