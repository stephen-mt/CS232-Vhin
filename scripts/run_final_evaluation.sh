#!/usr/bin/env bash
# Run independent, frozen benchmark conditions and package only reports + logs.
set -uo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f .env ]]; then
  echo 'Create .env from .env.example and configure optional Gemini models first.' >&2
  exit 2
fi
if ! docker info >/dev/null 2>&1; then echo 'Docker daemon unavailable.' >&2; exit 2; fi
if (($# == 0)); then set -- pdf_text layout ocr vision native tatqa; fi
for case_name in "$@"; do
  case "$case_name" in pdf_text|layout|ocr|vision|native|tatqa) ;; *) echo "Unknown condition: $case_name";exit 2;; esac
done
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo 'Tracked source differs from HEAD. Commit/stash changes before a reproducible benchmark.' >&2
  exit 2
fi
base="$PWD/data/final-eval"
stamp="$(date -u +%Y%m%dT%H%M%SZ)-$$"
run="$base/$stamp"
mkdir -p "$run/reports" "$run/work" "$base/cache" "$base/input" || exit 2
image="vhin-multimedia-eval:$(git rev-parse --short HEAD)"
reports="$run/reports"
{
  echo "commit=$(git rev-parse HEAD)"
  echo "started_utc=$(date -u +%FT%TZ)"
  echo "conditions=$*"
  echo 'dense_model=BAAI/bge-small-en-v1.5'
  echo 'embedding_device=cpu'
  echo 'native_model=ModernVBERT/colmodernvbert-hf'
  echo 'native_revision=main (resolved actual revision in measured JSON)'
  uname -sm
  if command -v lscpu >/dev/null; then lscpu | grep -E '^(CPU\(s\)|Model name|Architecture):'; fi
  if command -v free >/dev/null; then free -h; fi
} > "$reports/environment.txt"
printf 'condition\texit_code\telapsed_seconds\treport\n' > "$reports/status.tsv"
finish(){
  tar -czf "$run/vhin-evaluation-$stamp.tar.gz" -C "$reports" .
  echo "Return this archive: $run/vhin-evaluation-$stamp.tar.gz"
}
trap finish EXIT
if ! docker build --target multimedia-eval -t "$image" . 2>&1 | tee "$reports/build.log"; then exit 2; fi
docker image inspect "$image" --format 'image_id={{.Id}}' >> "$reports/environment.txt"
common=(--rm --user "$(id -u):$(id -g)" --env-file .env
 -e EMBEDDING_PROVIDER=local_cpu -e LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
 -e VHIN_OCR=on -e VHIN_VISUAL_MODEL=ModernVBERT/colmodernvbert-hf -e VHIN_VISUAL_REVISION=main
 -e VHIN_VISUAL_DEVICE=cpu -e VHIN_VISUAL_THREADS=4
 -v "$run:/work" -v "$base/input:/work/input" -v "$base/cache:/work/cache")
run_case(){
  local name="$1" start rc artifact
  shift; start=$SECONDS
  echo "=== $name ==="
  "$@" 2>&1 | tee "$reports/$name.log"
  rc=${PIPESTATUS[0]}
  artifact=missing; [[ -s "$reports/$name.json" ]] && artifact="$name.json"
  printf '%s\t%s\t%s\t%s\n' "$name" "$rc" "$((SECONDS-start))" "$artifact" >> "$reports/status.tsv"
  [[ "$rc" == 0 ]] || failures=$((failures+1))
}
mm(){
  local name="$1"; shift
  docker run "${common[@]}" "$image" --download --input-dir /work/input \
    --work-dir "/work/work/$name" --output "/work/reports/$name.json" "$@"
}
tatqa(){
  local file="$base/input/tatqa_dataset_test_gold.json"
  local url
  url=$(python3 -c 'import json;print(json.load(open("evaluation/tatqa_manifest.json"))["source_url"])') || return
  if [[ ! -s "$file" ]]; then
    curl --fail --location --retry 2 "$url" --output "$file.tmp" && mv "$file.tmp" "$file" || return 1
  fi
  docker run "${common[@]}" --entrypoint python "$image" evaluation/tatqa.py \
    --input /work/input/tatqa_dataset_test_gold.json --dense --output /work/reports/tatqa.json
}
failures=0
for name in "$@"; do
  case "$name" in
    pdf_text) run_case "$name" mm "$name" --processing pdf_text --no-vision ;;
    layout)   run_case "$name" mm "$name" --processing layout --no-vision ;;
    ocr)      run_case "$name" mm "$name" --processing ocr --no-vision ;;
    vision)   run_case "$name" mm "$name" --processing vision --require-vision ;;
    native)   run_case "$name" mm "$name" --native-only ;;
    tatqa)    run_case "$name" tatqa ;;
  esac
done
echo "Conditions with nonzero exit code: $failures. See status.tsv and per-condition logs."
((failures==0))
