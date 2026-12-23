#!/usr/bin/env bash
# Run from a trusted release/candidate source tree, as root.
set -Eeuo pipefail
umask 077
unit=homelab-touch-console.service
runtime=/opt/touchrack
config=/etc/touchrack
unitfile=/etc/systemd/system/$unit
backup_root=/var/backups
installer_parent=/opt
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
export SYSTEMD_COLORS=0 SYSTEMD_PAGER=cat PIP_PROGRESS_BAR=off
version() { "$runtime/venv/bin/python" -c 'from importlib.metadata import version; print(version("touchrack"))'; }
config_manifest() {
  (cd "$config" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum)
}
health() {
  local expected=$1 pid i
  [[ $(version) == "$expected" ]] || return 1
  systemctl is-active --quiet "$unit" || return 1
  pid=$(systemctl show -p MainPID --value "$unit") || return 1
  [[ $pid =~ ^[1-9][0-9]*$ ]] || return 1
  for ((i=0;i<6;i++)); do
    systemctl is-active --quiet "$unit" || return 1
    [[ $(systemctl show -p MainPID --value "$unit") == "$pid" ]] || return 1
    [[ $(systemctl show -p NRestarts --value "$unit") == 0 ]] || return 1
    sleep 5 || return 1
  done
  ps -o tty=,comm= --ppid "$pid" | awk '$1=="tty1" && $2=="homelab-console" {ok=1} END {exit !ok}' || return 1
  systemctl show "$unit" -p MainPID -p NRestarts -p ActiveState -p SubState
}
rollback() {
  echo ROLLBACK=START
  systemctl stop "$unit" || return 1
  # Do not destroy installer recovery artifacts or overwrite configuration.
  [[ ! -e $installer_parent/.touchrack-install.lock ]] || return 1
  local p
  for p in "$installer_parent"/.touchrack-old.* "$installer_parent"/.touchrack-unit.* "$installer_parent"/.touchrack-build.*; do
    [[ ! -e $p && ! -L $p ]] || return 1
  done
  if [[ -e $runtime ]]; then mv -- "$runtime" "$backup/failed-runtime" || return 1; fi
  cp -a -- "$backup/runtime" "$runtime" || return 1
  cp -a -- "$backup/unit" "$unitfile" || return 1
  systemctl daemon-reload || return 1
  systemctl start "$unit" || return 1
  health "$before" || return 1
  config_manifest > "$backup/config.rollback.sha256" || return 1
  cmp -s "$backup/config.sha256" "$backup/config.rollback.sha256" || { echo CONFIG_REVIEW_REQUIRED=YES; return 1; }
  echo ROLLBACK=PASS
}
finish() {
  local rc=$?
  trap - EXIT HUP INT TERM
  if ((armed)); then
    set +e
    rollback || echo ROLLBACK=FAIL_MANUAL_RECOVERY_REQUIRED
    ((rc != 0)) || rc=1
  fi
  echo "PRIVATE_BACKUP=$backup"
  echo "END_RC=$rc"
  exit "$rc"
}
main() {
  [[ $# == 2 ]] || { echo "Usage: sudo $0 EXPECTED_INSTALLED_VERSION TARGET_VERSION" >&2; return 2; }
  [[ $EUID == 0 ]] || { echo ROOT_REQUIRED; return 2; }
  local target=$2 source_version
  [[ $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+(rc[1-9][0-9]*)?$ && $target =~ ^[0-9]+\.[0-9]+\.[0-9]+(rc[1-9][0-9]*)?$ && $1 != "$target" ]] || { echo INVALID_VERSION_TRANSITION; return 2; }
  source_version=$(python3 -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb"))["project"]["version"])' "$source_dir/pyproject.toml")
  [[ $source_version == "$target" ]] || { echo SOURCE_VERSION_MISMATCH; return 2; }
  exec 9>/run/lock/touchrack-update.lock
  flock -n 9 || { echo UPDATE_ALREADY_RUNNING; return 2; }
  [[ ! -e $installer_parent/.touchrack-install.lock && -d $runtime && ! -L $runtime && -d $config && ! -L $config && -f $unitfile && ! -L $unitfile ]]
  systemctl is-active --quiet "$unit"
  before=$(version)
  [[ $before == "$1" ]] || { echo "UNEXPECTED_BASELINE=$before"; return 2; }
  echo "BEFORE_VERSION=$before TARGET_VERSION=$target"
  backup=$(mktemp -d "$backup_root/touchrack-update.XXXXXXXX")
  armed=0
  trap finish EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
  cp -a -- "$runtime" "$backup/runtime"
  cp -a -- "$config" "$backup/config"
  cp -a -- "$unitfile" "$backup/unit"
  config_manifest > "$backup/config.sha256"
  "$runtime/venv/bin/python" -m pip freeze --all > "$backup/dependencies.before.txt"
  echo BACKUP_COMPLETE=YES
  armed=1
  systemctl stop "$unit"
  bash "$source_dir/scripts/install-systemd.sh"
  [[ $(version) == "$target" ]]
  "$runtime/venv/bin/python" -m pip check
  "$runtime/venv/bin/python" -m pip freeze --all > "$backup/dependencies.after.txt"
  config_manifest > "$backup/config.after.sha256"
  cmp -s "$backup/config.sha256" "$backup/config.after.sha256"
  echo CONFIG_INTEGRITY=PASS
  systemctl start "$unit"
  health "$target"
  echo "AFTER_VERSION=$(version)"
  armed=0
  echo DEPLOYMENT_GATE=PASS
  echo PHYSICAL_SMOKE_GATE=PENDING
}
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
