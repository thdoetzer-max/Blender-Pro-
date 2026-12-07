# SPDX-License-Identifier: GPL-2.0-or-later

# AI-first configuration: a Blender that is only ever driven by scripts
# (`blender --python ...`, `--python-expr`, stdin), never by a person at a screen.
#
# Everything a human needs to operate Blender is switched off, everything a
# script can reach through `bpy` is kept.
#
# Example usage:
#   cmake -C../blender/build_files/cmake/config/blender_ai.cmake ../blender
#

# Start from the release feature set, so no data format or engine is missing.
include("${CMAKE_CURRENT_LIST_DIR}/blender_release.cmake")

# -----------------------------------------------------------------------------
# Off: human-only

# No window system, no event loop, no splash, icons or cursors.
set(WITH_HEADLESS            ON  CACHE BOOL "" FORCE)

# Input devices.
set(WITH_INPUT_NDOF          OFF CACHE BOOL "" FORCE)
set(WITH_INPUT_IME           OFF CACHE BOOL "" FORCE)
set(WITH_X11_XINPUT          OFF CACHE BOOL "" FORCE)
set(WITH_GHOST_XDND          OFF CACHE BOOL "" FORCE)

# VR headsets.
set(WITH_XR_OPENXR           OFF CACHE BOOL "" FORCE)

# Interface translations (the Python API is English only).
set(WITH_INTERNATIONAL       OFF CACHE BOOL "" FORCE)

# File-manager thumbnails.
set(WITH_BLENDER_THUMBNAILER OFF CACHE BOOL "" FORCE)

# Audio playback devices. Audaspace itself stays on (see below).
set(WITH_COREAUDIO           OFF CACHE BOOL "" FORCE)
set(WITH_JACK                OFF CACHE BOOL "" FORCE)
set(WITH_OPENAL              OFF CACHE BOOL "" FORCE)
set(WITH_PIPEWIRE            OFF CACHE BOOL "" FORCE)
set(WITH_PULSEAUDIO          OFF CACHE BOOL "" FORCE)
set(WITH_SDL_AUDIO           OFF CACHE BOOL "" FORCE)
set(WITH_WASAPI              OFF CACHE BOOL "" FORCE)

# Manual page.
set(WITH_DOC_MANPAGE         OFF CACHE BOOL "" FORCE)

# -----------------------------------------------------------------------------
# On: explicitly kept, although `blender_headless.cmake` drops them

# Video output, and sound mixed into rendered video.
set(WITH_CODEC_FFMPEG        ON  CACHE BOOL "" FORCE)
set(WITH_AUDASPACE           ON  CACHE BOOL "" FORCE)
set(WITH_CODEC_SNDFILE       ON  CACHE BOOL "" FORCE)
