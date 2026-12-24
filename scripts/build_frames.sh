#!/bin/sh
# Re-encode the committed gameplay captures for the site. No crop, retouch or colour change.
# Needs avifenc, cwebp and ImageMagick.
set -eu
cd "$(dirname "$0")/.."
out=site/assets/frames
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
frame() {
  magick "$2" -strip -resize '1920x>' "$tmp/1920.png"
  magick "$2" -strip -resize '1280x>' "$tmp/1280.png"
  magick "$2" -strip -resize '480x>' "$tmp/480.png"
  avifenc -q 62 -s 4 -d 8 -y 420 "$tmp/1920.png" "$out/$1-1920.avif" >/dev/null
  avifenc -q 58 -s 4 -d 8 -y 420 "$tmp/1280.png" "$out/$1-1280.avif" >/dev/null
  cwebp -quiet -q 78 "$tmp/1920.png" -o "$out/$1-1920.webp"
  cwebp -quiet -q 72 "$tmp/480.png" -o "$out/$1-480.webp"
  # The blurred stand-in the page paints before any image arrives.
  magick "$2" -strip -resize 32x18! "$tmp/tiny.png"
  cwebp -quiet -q 50 "$tmp/tiny.png" -o "$out/$1-tiny.webp"
}
frame max32 recipes/m4-max32/gameplay.png
frame vibrant16 recipes/m4-vibrant16/gameplay.png
frame farhorizon recipes/m4-far-horizon/gameplay.png
frame clearwater24 workloads/overworld-v1/showcase.png
frame wideview recipes/m4-wide24/gameplay.png
frame vista recipes/m4-far-horizon/vista.png
