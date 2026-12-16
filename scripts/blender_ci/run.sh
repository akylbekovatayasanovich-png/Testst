#!/usr/bin/env bash
set -euo pipefail

repo="${GITHUB_REPOSITORY:-}"
allowed_repo="${BLENDER_CI_ALLOWED_REPOSITORY:-}"
if [[ "${GITHUB_ACTIONS:-}" != true || "${CI:-}" != true \
    || ! "$allowed_repo" =~ ^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$ \
    || "${repo,,}" != "${allowed_repo,,}" ]]; then
  printf '%s\n' 'Rendering is permitted only in GitHub Actions for the explicitly selected repository.' >&2
  exit 2
fi

if [[ $# != 2 || ( "$1" != preview && "$1" != engine-ab ) ]]; then
  printf '%s\n' 'Usage: run.sh {preview|engine-ab} RUNNER_TEMP/OUTPUT_DIRECTORY' >&2
  exit 2
fi

mode="$1"
if [[ "$mode" == preview && "${PREVIEW_ENGINE:-unselected}" != eevee && "${PREVIEW_ENGINE:-unselected}" != cycles ]]; then
  printf '%s\n' 'Preview requires a selected engine following the engine-ab review.' >&2
  exit 2
fi
out="$(realpath -m -- "$2")"
base="$(realpath -- "${RUNNER_TEMP:?}")"
if [[ "$out" != "$base/blender-regression" || -e "$out" ]]; then
  printf '%s\n' 'The render requires the fresh designated runner temporary directory.' >&2
  exit 2
fi

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd -- "$root"
mkdir -p -- "$out/work/frames" "$out/deliver"
for required in blender xvfb-run ffmpeg ffprobe python3; do
  command -v "$required" >/dev/null || { printf 'Missing command: %s\n' "$required" >&2; exit 2; }
done

runner=(xvfb-run -a -s '-screen 0 1920x1080x24' blender \
  --background --factory-startup --disable-autoexec --threads 4 --python-exit-code 1)
"${runner[@]}" --python scripts/build_test_scene.py -- --output "$out/work/scene.blend"
test -s "$out/work/scene.blend"

"${runner[@]}" "$out/work/scene.blend" --python scripts/blender_ci/render.py \
  -- "$mode" "$out/work/frames" "$out/work/settings.json"

if [[ "$mode" == preview ]]; then
  python3 scripts/blender_ci/check_preview.py frames "$out/work/frames"
  ffmpeg -hide_banner -nostdin -v error -xerror -framerate 25 -start_number 1 \
    -i "$out/work/frames/frame_%04d.png" -frames:v 225 -an \
    -vf 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p' \
    -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc iec61966-2-1 \
    -c:v libx264 -preset slow -crf 16 -movflags +faststart "$out/deliver/preview.mp4"
  ffmpeg -hide_banner -nostdin -v error -xerror -i "$out/deliver/preview.mp4" \
    -map 0:v:0 -f null -
  python3 scripts/blender_ci/check_preview.py video "$out/deliver/preview.mp4" \
    --settings "$out/work/settings.json" --scene "$out/work/scene.blend" --commit "$GITHUB_SHA" \
    --report "$out/deliver/validation.json"
else
  for file in cycles_0008.png eevee_0008.png cycles_0113.png eevee_0113.png; do
    test -f "$out/work/frames/$file"
    test ! -L "$out/work/frames/$file"
    install -m 0644 "$out/work/frames/$file" "$out/deliver/$file"
  done
  python3 scripts/blender_ci/check_preview.py engine-ab "$out/deliver" \
    --settings "$out/work/settings.json" --scene "$out/work/scene.blend" --commit "$GITHUB_SHA" \
    --report "$out/deliver/validation.json"
fi

if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  # No paths, scene objects, secrets, stills, or rendered pixels in this public step log.
  {
    printf '%s\n\n' '### Blender example technical verification'
    printf '%s\n' 'Validation passed. This does not establish visual fidelity to any reference.'
    printf 'Mode: %s · output manifest SHA-256: %s\n' "$mode" \
      "$(sha256sum "$out/deliver/validation.json" | cut -d ' ' -f1)"
  } >> "$GITHUB_STEP_SUMMARY"
fi
