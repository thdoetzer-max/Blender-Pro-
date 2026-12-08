# A headless Blender for an agent: Python 3.13 with Blender as the bpy module (FFmpeg inside).
#   docker build -t blender-ai-first .
#   docker run --rm blender-ai-first                  # doctor: what works here
#   docker run --rm -it -v "$PWD/work:/work" blender-ai-first bash
#       then: python3 client.py start; python3 client.py help
# --build-arg BASE=... builds on another Debian or Ubuntu image with Python 3.13 (bpy needs it).
ARG BASE=python:3.13-slim
FROM ${BASE}

# What bpy loads although it opens no window: X11 client libraries, OpenGL and EGL (Mesa:
# Workbench and EEVEE draw in software), OpenMP for Cycles.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libx11-6 libxrender1 libxxf86vm1 libxfixes3 libxi6 libxkbcommon0 libsm6 libice6 \
        libgl1 libegl1 libglx-mesa0 libgl1-mesa-dri libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY . /tmp/blender-ai-first
RUN pip install --no-cache-dir "/tmp/blender-ai-first[bpy]" && rm -rf /tmp/blender-ai-first

# The folder the agent works in gets client.py, CLAUDE.md and .claude/settings.json at the
# start, also when it is a folder mounted from outside.
WORKDIR /work
ENTRYPOINT ["sh", "-c", "test -f client.py || blender-ai-first init . > /dev/null; exec \"$@\"", "--"]
CMD ["python3", "client.py", "doctor"]
