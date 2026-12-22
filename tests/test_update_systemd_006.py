from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/update-systemd.sh'


def shell(body):
    return subprocess.run(['bash', '-c', 'source "$1"\n' + body, 'test', str(SCRIPT)], capture_output=True, text=True)


def test_source_is_inert():
    result = shell('echo sourced')
    assert result.returncode == 0
    assert result.stdout == 'sourced\n'


def test_missing_arguments_rejected():
    result = shell('main')
    assert result.returncode == 2
    assert 'Usage:' in result.stderr


def test_health_rejects_wrong_version():
    result = shell('version() { echo 5.0.0; }; health 5.0.1')
    assert result.returncode != 0


def test_health_rejects_inactive_service():
    result = shell('version() { echo 5.0.1; }; systemctl() { return 1; }; health 5.0.1')
    assert result.returncode != 0


def test_health_rejects_restart():
    result = shell('''version() { echo 5.0.1; }
systemctl() { case "$*" in *MainPID*) echo 42;; *NRestarts*) echo 1;; esac; }
sleep() { :; }
health 5.0.1''')
    assert result.returncode != 0


def test_health_accepts_stable_child():
    result = shell('''version() { echo 5.0.1; }
systemctl() { case "$*" in *MainPID*--value*) echo 42;; *NRestarts*--value*) echo 0;; esac; }
sleep() { :; }
ps() { echo 'tty1 homelab-console'; }
health 5.0.1''')
    assert result.returncode == 0, result.stderr


def test_rollback_restores_runtime_and_unit(tmp_path):
    # All mutations are confined to pytest's temporary directory.
    result = subprocess.run(['bash', '-c', '''
source "$1"
root=$2
installer_parent="$root"
runtime="$root/runtime"; config="$root/config"; unitfile="$root/unit"
backup="$root/backup"; before=5.0.1
mkdir -p "$runtime" "$config" "$backup/runtime"
echo candidate > "$runtime/version"
echo stable > "$backup/runtime/version"
echo candidate-unit > "$unitfile"
echo stable-unit > "$backup/unit"
echo preserved > "$config/settings"
config_manifest > "$backup/config.sha256"
systemctl() { :; }
health() { [[ $1 == 5.0.1 ]] && grep -qx stable "$runtime/version"; }
rollback
[[ $(cat "$runtime/version") == stable ]]
[[ $(cat "$backup/failed-runtime/version") == candidate ]]
[[ $(cat "$unitfile") == stable-unit ]]
[[ $(cat "$config/settings") == preserved ]]
''', 'test', str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'ROLLBACK=PASS' in result.stdout


def test_rollback_does_not_overwrite_configuration(tmp_path):
    result = subprocess.run(['bash', '-c', '''
source "$1"
root=$2
installer_parent="$root"
runtime="$root/runtime"; config="$root/config"; unitfile="$root/unit"
backup="$root/backup"; before=5.0.1
mkdir -p "$runtime" "$config" "$backup/runtime"
echo stable > "$backup/unit"
echo original > "$config/settings"
config_manifest > "$backup/config.sha256"
echo changed > "$config/settings"
systemctl() { :; }; health() { :; }
if rollback; then exit 99; fi
[[ $(cat "$config/settings") == changed ]]
''', 'test', str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'CONFIG_REVIEW_REQUIRED=YES' in result.stdout


def test_rc_version_transition_syntax():
    predicate = next(line.strip().split(" || ", 1)[0] for line in SCRIPT.read_text().splitlines() if "INVALID_VERSION_TRANSITION" in line)
    for before, target, expected in [("5.0.1", "5.0.2rc1", 0), ("5.0.2rc1", "5.0.2", 0), ("5.0.2rc1", "5.0.2rc1", 1), ("5.0.1", "5.0.2rc0", 1), ("5.0.1", "5.0.2rc1;bad", 1)]:
        result = subprocess.run(["bash", "-c", 'target=$2; ' + predicate, "test", before, target])
        assert result.returncode == expected
