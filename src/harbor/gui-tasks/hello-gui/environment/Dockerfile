# Desktop image for Harbor's Computer-1 (CUA) agent.
#
# Computer-1 does NOT install anything itself — at session start it shells out
# (via BaseEnvironment.exec) to launch Xvfb / startxfce4 / x11vnc / chromium and
# to screenshot with `import` (ImageMagick) + `cwebp`. So every one of those
# binaries must already be on the image. It only `command -v`-checks; it never
# apt-installs. This image provides the full desktop toolchain it expects.
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        # --- X server + a real desktop session ---
        xvfb \
        xfce4 \
        xfce4-terminal \
        dbus-x11 \
        x11-utils \
        # --- input injection + window control (Computer-1 drives these) ---
        xdotool \
        wmctrl \
        # --- screenshot pipeline: `import` (ImageMagick) -> `cwebp` (webp) ---
        imagemagick \
        webp \
        # --- VNC so you can watch the agent live (best-effort in Computer-1) ---
        x11vnc \
        # --- the app Computer-1 launches by default ---
        chromium \
        # --- misc ---
        ca-certificates curl procps \
    && rm -rf /var/lib/apt/lists/*

# Computer-1 launches chromium from /usr/bin/chromium; on debian the package
# installs it there already, but symlink defensively in case it's chromium-browser.
RUN [ -x /usr/bin/chromium ] || ln -sf "$(command -v chromium || command -v chromium-browser)" /usr/bin/chromium

WORKDIR /root
