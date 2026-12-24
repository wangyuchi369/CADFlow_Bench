# Linux x86-64. Keep FreeCAD's Qt/Python stack separate from KiCad's.
FROM ubuntu:24.04 AS freecad
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl bzip2
RUN curl -fsSL https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2 -o /tmp/mm.tar.bz2 \
    && echo 'ac4e93e4e20c41525042e7c789efc6a3a615a954dfed52afebe83ddafe4199ad  /tmp/mm.tar.bz2' | sha256sum -c - \
    && tar -xjf /tmp/mm.tar.bz2 -C /tmp bin/micromamba \
    && /tmp/bin/micromamba create -y -r /opt/mamba -p /opt/cad -c conda-forge freecad=1.1.3 python=3.11

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    software-properties-common ca-certificates curl git xz-utils python3 python3-venv \
    xvfb xauth libgl1 libegl1 libxkbcommon-x11-0 fonts-dejavu-core \
    && add-apt-repository -y ppa:kicad/kicad-9.0-releases \
    && apt-get update && apt-get install -y --no-install-recommends \
    kicad kicad-symbols kicad-footprints python3-pil poppler-utils librsvg2-bin \
    && rm -rf /var/lib/apt/lists/*
COPY --from=freecad /opt/cad /opt/cad
RUN printf '%s\n' '#!/bin/sh' 'unset LD_LIBRARY_PATH PYTHONPATH' \
    'export PYTHONHOME=/opt/cad PATH=/opt/cad/bin:$PATH' \
    'export QT_PLUGIN_PATH=/opt/cad/lib/qt6/plugins LIBGL_ALWAYS_SOFTWARE=1' \
    'exec /opt/cad/bin/freecad "$@"' > /usr/local/bin/freecad \
    && chmod +x /usr/local/bin/freecad
# Public Node distribution; Harbor installs the selected agent CLI.
RUN curl -fsSL https://nodejs.org/dist/v22.17.0/node-v22.17.0-linux-x64.tar.xz \
    | tar -xJ -C /usr/local --strip-components=1
COPY cadflow/__init__.py cadflow/native.py cadflow/mcp.py /opt/cadflow/cadflow/
ENV PYTHONPATH=/opt/cadflow
RUN printf '#!/bin/sh\nexec python3 -c "from cadflow.native import main; main()" "$@"\n' > /usr/local/bin/cadflow-native \
    && chmod +x /usr/local/bin/cadflow-native \
    && mkdir -p /opt/cadflow-runtime \
    && dpkg-query -W > /opt/cadflow-runtime/packages.txt \
    && kicad-cli --version > /opt/cadflow-runtime/kicad-version.txt \
    && python3 -c 'import pcbnew; assert pcbnew.GetBuildVersion().startswith("9.")' \
    && echo 'import FreeCAD, Part; print("CADFlow-FreeCAD=" + ".".join(FreeCAD.Version()[:3]))' > /tmp/version.py \
    && cadflow-native /tmp/version.py > /opt/cadflow-runtime/freecad-version.txt \
    && grep -Fx 'CADFlow-FreeCAD=1.1.3' /opt/cadflow-runtime/freecad-version.txt \
    && rm /tmp/version.py
WORKDIR /workspace
CMD ["sleep", "infinity"]
