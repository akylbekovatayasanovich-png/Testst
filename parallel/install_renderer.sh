#!/usr/bin/env bash
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${GITHUB_REPOSITORY:-}" == akylbekovatayasanovich-png/Testst ]] || exit 2
kind="${1:-render}"
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends ffmpeg
fi
if [[ "$kind" == encode ]]; then exit 0; fi
if ! command -v xvfb-run >/dev/null || ! command -v xauth >/dev/null ||
   ! ldconfig -p | grep 'libEGL.so.1' >/dev/null; then
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends     libegl1 libgl1 libgl1-mesa-dri libx11-6 libxfixes3 libxi6 libxkbcommon0     libxrender1 libxxf86vm1 xauth xvfb
fi
archive=blender-5.3.1-linux-x64.tar.xz
digest=32949925325bb85ee4273ea4c05841aa7abad81c5549c1543409f6824bc182fe
d="$RUNNER_TEMP/blender-runtime"
mkdir -p "$d"
cd "$d"
check() { printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --strict --status; }
if ! check; then
  for source in https://mirror.blender.org https://download.blender.org; do
    rm -f -- "$archive"
    if curl --fail --silent --show-error --location --retry 2 --connect-timeout 15         --proto '=https' --proto-redir '=https' --max-time 240         "$source/release/Blender5.3/$archive" -o "$archive" && check; then break; fi
  done
fi
check
mkdir -p "$RUNNER_TEMP/blender-unpacked"
tar -xJf "$archive" -C "$RUNNER_TEMP/blender-unpacked"
bin="$RUNNER_TEMP/blender-unpacked/blender-5.3.1-linux-x64"
"$bin/blender" --version | sed -n '1p'
printf '%s\n' "$bin" >> "$GITHUB_PATH"
