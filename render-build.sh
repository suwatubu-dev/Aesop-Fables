#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt

# ติดตั้ง FFmpeg สำหรับตัดต่อวิดีโอฟรี
STORAGE_DIR=/opt/render/project/.render
if [[ ! -d $STORAGE_DIR/ffmpeg ]]; then
  echo "...Downloading FFmpeg"
  mkdir -p $STORAGE_DIR/ffmpeg
  cd $STORAGE_DIR/ffmpeg
  wget -q https://johnvansickle.com
  tar -xf ffmpeg-release-amd64-static.tar.xz --strip-components=1
  rm ffmpeg-release-amd64-static.tar.xz
fi
