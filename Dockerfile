FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg intel-media-va-driver iproute2 fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=build_ca,target=/run/secrets/build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi && \
    pip install --no-cache-dir 'Pillow>=11,<13' obsws-python==1.8.1 PyATEMMax==1.0b9 websocket-client==1.9.2
ENV HOME=/tmp PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY bridge.py dashboard.html relay.py LICENSE-MediaMTX control.py tally.py production.py ptz_outputs.py capacity.py multiview.py iriz.py ./
COPY --chmod=755 mediamtx ./
RUN chmod 644 *.py dashboard.html LICENSE-MediaMTX && ./mediamtx --version && python bridge.py --help >/dev/null
USER 1000:1000
ENTRYPOINT ["python","bridge.py","serve","--config","/data/cameras.json"]
