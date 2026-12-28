#!/usr/bin/env bash
set -euo pipefail
tag="v$HUB_VERSION"
require_main() {
  test "$GITHUB_REPOSITORY" = fabegalo/native-hub
  test "$GITHUB_REF" = "refs/tags/$tag"
  test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
  test "$(git rev-parse "$tag^{commit}")" = "$GITHUB_SHA"
  test "$(git ls-remote origin refs/heads/main | cut -f1)" = "$GITHUB_SHA"
  test "$(git ls-remote origin "refs/tags/$tag" | cut -f1)" = "$GITHUB_SHA"
}
require_main
assets=()
for target in windows-x64 windows-arm64 linux-x64 linux-arm64 macos-x64 macos-arm64; do
  suffix=zip
  if [[ "$target" = linux-* ]]; then suffix=tar.gz; fi
  name="native-hub-$HUB_VERSION-$target.$suffix"
  test -s "packages/$name"
  (cd packages && sha256sum --check "$name.sha256")
  gh attestation verify "packages/$name" --repo "$GITHUB_REPOSITORY" --source-digest "$GITHUB_SHA" --source-ref "$GITHUB_REF"
  assets+=("packages/$name")
done
notes="docs/releases/$HUB_VERSION"
title="$(head -1 "$notes.md")"
{ tail -n +2 "$notes.md"; echo; tail -n +2 "$notes.pt-BR.md"; } > notes.md
flags=()
if [[ "$HUB_VERSION" = *-* ]]; then flags+=(--prerelease); fi
if gh release view "$tag" --json isDraft > prior.json 2>/dev/null; then
  jq -e '.isDraft == true' prior.json
  gh release upload "$tag" "${assets[@]}" --clobber
else
  gh release create "$tag" --verify-tag --target "$GITHUB_SHA" --draft "${flags[@]}" --title "$title" --notes-file notes.md "${assets[@]}"
fi
gh release view "$tag" --json isDraft,assets | jq -e '.isDraft and (.assets | length == 6)'
mkdir verified
gh release download "$tag" --dir verified
for asset in "${assets[@]}"; do cmp "$asset" "verified/${asset##*/}"; done
require_main
gh release edit "$tag" --draft=false
