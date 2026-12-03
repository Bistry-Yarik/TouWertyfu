#!/usr/bin/env bash
set -euo pipefail

: "${TWF_ANDROID_PLATFORM:?Path to the API 35 android.jar}"
: "${TWF_ANDROID_TOOLS:?Path to Android SDK build-tools 35}"
: "${TWF_ANDROID_KEYSTORE:?Path to signing keystore}"
: "${TWF_ANDROID_KEYPASS_FILE:?Path to the keystore password file}"

project=$(cd -- "$(dirname -- "$0")/.." && pwd)
output=$(realpath -m -- "${1:-TouWertyfu.apk}")
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
mkdir -p "$build"/{classes,dex,assets/levels,assets/music,res/drawable-nodpi,res/values}
cp "$project"/{index.html,logo.png} "$build/assets/"
cp "$project"/levels/*.{json,mp4} "$build/assets/levels/"
cp "$project"/music/*.wav "$build/assets/music/"
cp "$project/android/res/values/"*.xml "$build/res/values/"
cp "$project/logo.png" "$build/res/drawable-nodpi/touwertyfu.png"

"$TWF_ANDROID_TOOLS/aapt2" compile --dir "$build/res" -o "$build/resources.zip"
"$TWF_ANDROID_TOOLS/aapt2" link -I "$TWF_ANDROID_PLATFORM" --manifest "$project/android/AndroidManifest.xml" \
  -A "$build/assets" -0 mp4 -0 wav -o "$build/unsigned.apk" "$build/resources.zip"

sources=("$project/android/src/ru/touwertyfu/"*.java)
if [[ -n ${TWF_ANDROID_ECJ:-} ]]; then
  java -jar "$TWF_ANDROID_ECJ" -source 1.8 -target 1.8 -proc:none \
    -classpath "$TWF_ANDROID_PLATFORM" -d "$build/classes" "${sources[@]}"
else
  javac --release 8 -proc:none -classpath "$TWF_ANDROID_PLATFORM" \
    -d "$build/classes" "${sources[@]}"
fi
find "$build/classes" -name '*.class' -print0 | xargs -0 "$TWF_ANDROID_TOOLS/d8" \
  --lib "$TWF_ANDROID_PLATFORM" --min-api 23 --output "$build/dex"
(cd "$build/dex" && zip -0q "$build/unsigned.apk" classes.dex)
"$TWF_ANDROID_TOOLS/zipalign" -f 4 "$build/unsigned.apk" "$build/aligned.apk"
"$TWF_ANDROID_TOOLS/apksigner" sign --ks "$TWF_ANDROID_KEYSTORE" \
  --ks-key-alias touwertyfu --ks-pass "file:$TWF_ANDROID_KEYPASS_FILE" \
  --out "$output" "$build/aligned.apk"
"$TWF_ANDROID_TOOLS/apksigner" verify "$output"
