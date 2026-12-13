#!/usr/bin/env bash
set -euo pipefail

# One-line installer for mino-runner (CCG Fabric Playwright/Appium CLI executor).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/runner/install.sh | bash
# Optional env overrides:
#   MINO_RUNNER_VERSION  Pin a specific release version (e.g. 0.1.0)
#   MINO_RUNNER_SPEC     Install an explicit wheel URL, local path, or PEP 508 spec
#   MINO_RUNNER_REPO     GitHub owner/repo (default: Cpc0101/mino)
#   MINO_RUNNER_NO_CHECK Set to 1 to skip the post-install `mino-runner check --json`

REPO="${MINO_RUNNER_REPO:-Cpc0101/mino}"
VERSION="${MINO_RUNNER_VERSION:-}"
SPEC="${MINO_RUNNER_SPEC:-}"

log() {
  printf '[mino-runner] %s\n' "$*" >&2
}

require_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    log "ERROR: python3 (>=3.11) is required."
    exit 1
  fi
  python3 -c 'import sys; assert sys.version_info >= (3, 11), f"Python >=3.11 required, found {sys.version}"'
}

resolve_spec() {
  if [ -n "$SPEC" ]; then
    printf '%s\n' "$SPEC"
    return
  fi

  if [ -n "$VERSION" ]; then
    local clean_ver="${VERSION#runner-v}"
    clean_ver="${clean_ver#v}"
    printf 'https://github.com/%s/releases/download/runner-v%s/mino_runner-%s-py3-none-any.whl\n' \
      "$REPO" "$clean_ver" "$clean_ver"
    return
  fi

  local wheel_url=""
  if command -v curl >/dev/null 2>&1; then
    wheel_url="$(
      curl -fsSL --connect-timeout 5 --max-time 15 \
        "https://api.github.com/repos/${REPO}/releases?per_page=20" 2>/dev/null \
      | python3 -c '
import json, sys
try:
    releases = json.load(sys.stdin)
except Exception:
    sys.exit(0)
if not isinstance(releases, list):
    sys.exit(0)
for rel in releases:
    if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
        continue
    tag = str(rel.get("tag_name") or "")
    if not tag.startswith("runner-v"):
        continue
    for asset in rel.get("assets") or []:
        url = str(asset.get("browser_download_url") or "")
        if url.endswith(".whl") and "mino_runner-" in url:
            print(url)
            sys.exit(0)
' || true
    )"
  fi

  if [ -n "$wheel_url" ]; then
    printf '%s\n' "$wheel_url"
  else
    printf 'git+https://github.com/%s.git#subdirectory=runner\n' "$REPO"
  fi
}

install_package() {
  local target="$1"
  if command -v pipx >/dev/null 2>&1; then
    log "Installing via pipx: $target"
    pipx install --force "$target"
  elif command -v uv >/dev/null 2>&1; then
    log "Installing via uv tool: $target"
    uv tool install --force "$target"
  else
    log "Installing via python3 -m pip: $target"
    if ! python3 -m pip install --user --upgrade "$target"; then
      log "Retrying pip install with --break-system-packages (PEP 668 environment)"
      python3 -m pip install --user --upgrade --break-system-packages "$target"
    fi
  fi
}

verify_install() {
  if [ "${MINO_RUNNER_NO_CHECK:-0}" = "1" ]; then
    return
  fi
  if command -v mino-runner >/dev/null 2>&1; then
    log "Installed: $(command -v mino-runner)"
    mino-runner check --json
  else
    log "Warning: mino-runner not on PATH yet; verifying via python3 -m mino_runner"
    python3 -m mino_runner check --json
  fi
}

main() {
  require_python
  local target
  target="$(resolve_spec)"
  install_package "$target"
  verify_install
}

main "$@"
