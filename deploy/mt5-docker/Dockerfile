# MT5 execution container (VPS2 topup-engine)
# WineHQ stable + Xvfb + Windows Python 3.11 + MetaTrader5 terminal
# MetaTrader5 python pkg is Windows-only -> python itself runs under wine.

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV WINEDEBUG=-all
ENV DISPLAY=:99
ENV WINEARCH=win64
ENV WINEPREFIX=/opt/wine
ENV PYTHON_DIR='C:\Python311'

# WineHQ repo (stable 11)
RUN dpkg --add-architecture i386 && \
    mkdir -pm755 /etc/apt/keyrings && \
    wget -q -O /etc/apt/keyrings/winehq-archive.key https://dl.winehq.org/wine-builds/winehq.key && \
    wget -q -NP /etc/apt/sources.list.d/ https://dl.winehq.org/wine-builds/ubuntu/dists/jammy/winehq-jammy.sources && \
    apt-get update -qq && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --install-recommends \
        winehq-stable \
        xvfb \
        x11vnc \
        wget \
        unzip \
        xauth \
        procps \
        curl \
        ca-certificates \
        && rm -rf /var/lib/apt/lists/*

# Windows Python 3.11 (MetaTrader5 wheel is windows-only)
RUN mkdir -p /opt/setup && cd /opt/setup && \
    wget -q https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe && \
    wine /opt/setup/python-3.11.9-amd64.exe /quiet InstallAllUsers=1 PrependPath=1 \
        TargetDir=C:\\Python311 \
    && rm -rf /opt/setup

# MT5 terminal installer + data dir (server list + account config)
COPY mt5setup.exe /opt/mt5setup.exe
COPY mt5_data/ /opt/mt5_data/

# Entrypoint: Xvfb + install terminal + login
COPY entrypoint.sh /opt/entrypoint.sh
RUN chmod +x /opt/entrypoint.sh

WORKDIR /opt/mt5
ENTRYPOINT ["/opt/entrypoint.sh"]
