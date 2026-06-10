# ==========================================
# STAGE 1: Compile & Gather Binaries (Go & Release Assets)
# ==========================================
FROM golang:1.25-alpine AS tool-builder
RUN apk add --no-cache git curl unzip

WORKDIR /tools

# 1. ProjectDiscovery Suite (Safely provided via native pre-compiled linux_arm64 binaries)
RUN curl -L -o dnsx.zip https://github.com/projectdiscovery/dnsx/releases/download/v1.2.3/dnsx_1.2.3_linux_arm64.zip && unzip -o dnsx.zip -d /tools/ && chmod +x /tools/dnsx && rm dnsx.zip
RUN curl -L -o httpx.zip https://github.com/projectdiscovery/httpx/releases/download/v1.9.0/httpx_1.9.0_linux_arm64.zip && unzip -o httpx.zip -d /tools/ && chmod +x /tools/httpx && rm httpx.zip
RUN curl -L -o subfinder.zip https://github.com/projectdiscovery/subfinder/releases/download/v2.13.0/subfinder_2.13.0_linux_arm64.zip && unzip -o subfinder.zip -d /tools/ && chmod +x /tools/subfinder && rm subfinder.zip
RUN curl -L -o naabu.zip https://github.com/projectdiscovery/naabu/releases/download/v2.5.0/naabu_2.5.0_linux_arm64.zip && unzip -o naabu.zip -d /tools/ && chmod +x /tools/naabu && rm naabu.zip
RUN curl -L -o nuclei.zip https://github.com/projectdiscovery/nuclei/releases/download/v3.8.0/nuclei_3.8.0_linux_arm64.zip && unzip -o nuclei.zip -d /tools/ && chmod +x /tools/nuclei && rm nuclei.zip
RUN curl -L -o katana.zip https://github.com/projectdiscovery/katana/releases/download/v1.6.1/katana_1.6.1_linux_arm64.zip && unzip -o katana.zip -d /tools/ && chmod +x /tools/katana && rm katana.zip
RUN curl -L -o uncover.zip https://github.com/projectdiscovery/uncover/releases/download/v1.2.0/uncover_1.2.0_linux_arm64.zip && unzip -o uncover.zip -d /tools/ && chmod +x /tools/uncover && rm uncover.zip
RUN curl -L -o alterx.zip https://github.com/projectdiscovery/alterx/releases/download/v0.1.0/alterx_0.1.0_linux_arm64.zip && unzip -o alterx.zip -d /tools/ && chmod +x /tools/alterx && rm alterx.zip

# 2. FIXED: Correct string pointer target identifier for Findomain ARM execution
RUN curl -L -o findomain.zip https://github.com/Findomain/Findomain/releases/download/10.0.1/findomain-aarch64.zip && unzip -o findomain.zip -d /tools/ && chmod +x /tools/findomain && rm findomain.zip

# 3. FIXED: Tools missing native archives compiled directly from source for multi-arch safety
RUN go install github.com/owasp-amass/amass/v4/cmd/amass@v4.2.0 && mv /go/bin/amass /tools/
RUN go install github.com/tomnomnom/assetfinder@v0.1.1 && mv /go/bin/assetfinder /tools/

# 4. Standard Go Utilities
RUN go install github.com/gwen001/github-subdomains@latest && mv /go/bin/github-subdomains /tools/
RUN go install -v github.com/projectdiscovery/chaos-client/cmd/chaos@latest && mv /go/bin/chaos /tools/
RUN go install github.com/glebarez/cero@latest && mv /go/bin/cero /tools/


# ==========================================
# STAGE 2: Core Python & Execution Stack Environment
# ==========================================
FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/usr/local/bin:${PATH}"

# Install necessary OS tools, network tools, and compilation libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    whois \
    libpcap-dev \
    nmap \
    unzip \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy compiled/downloaded binary files into system executable path
COPY --from=tool-builder /tools/dnsx /usr/local/bin/
COPY --from=tool-builder /tools/httpx /usr/local/bin/pd-httpx
COPY --from=tool-builder /tools/subfinder /usr/local/bin/
COPY --from=tool-builder /tools/naabu /usr/local/bin/
COPY --from=tool-builder /tools/nuclei /usr/local/bin/
COPY --from=tool-builder /tools/katana /usr/local/bin/
COPY --from=tool-builder /tools/uncover /usr/local/bin/
COPY --from=tool-builder /tools/alterx /usr/local/bin/
COPY --from=tool-builder /tools/amass /usr/local/bin/
COPY --from=tool-builder /tools/github-subdomains /usr/local/bin/
COPY --from=tool-builder /tools/assetfinder /usr/local/bin/
COPY --from=tool-builder /tools/findomain /usr/local/bin/
COPY --from=tool-builder /tools/chaos /usr/local/bin/
COPY --from=tool-builder /tools/cero /usr/local/bin/

# Install 'uv' package installer manager globally
RUN pip install --no-cache-dir uv

# Download, isolate, sync and build theHarvester dependencies using uv
RUN curl -L -o theHarvester.tar.gz https://github.com/laramies/theHarvester/archive/refs/tags/4.10.1.tar.gz && \
    tar -xzf theHarvester.tar.gz -C /opt/ && \
    mv /opt/theHarvester-4.10.1 /opt/theHarvester && \
    rm theHarvester.tar.gz && \
    cd /opt/theHarvester && \
    uv sync

# Set primary working path directory for code setup
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install -U --user shodan

COPY server.py .
COPY tools/ ./tools/

# Setup application wordlists directory & download target assets safely
RUN mkdir -p /app/wordlists
RUN curl -L -o /app/wordlists/directory-list-2.3-small.txt https://raw.githubusercontent.com/brutalgg/dirbuster-wordlist/refs/heads/master/directory-list-2.3-small.txt && \
    curl -L -o /app/wordlists/directory-list-2.3-medium.txt https://raw.githubusercontent.com/brutalgg/dirbuster-wordlist/refs/heads/master/directory-list-2.3-medium.txt && \
    curl -L -o /app/wordlists/directory-list-2.3-large.txt https://raw.githubusercontent.com/brutalgg/dirbuster-wordlist/refs/heads/master/directory-list-2.3-big.txt && \
    curl -L -o /app/wordlists/dns-Jhaddix.txt https://raw.githubusercontent.com/danielmiessler/SecLists/master/Discovery/DNS/dns-Jhaddix.txt && \
    curl -L -o /app/wordlists/httparchive_subdomains_2026_02_27.txt https://wordlists-cdn.assetnote.io/data/automated/httparchive_subdomains_2026_02_27.txt

# Provision Nuclei Vulnerability template sets
WORKDIR /app/nuclei/template
RUN curl -L -o templates.zip https://github.com/projectdiscovery/nuclei-templates/archive/refs/tags/v10.4.3.zip \
    && unzip -o templates.zip \
    && rm templates.zip

# Reset runtime focus target back to home root path directory layout
WORKDIR /app
EXPOSE 5000

CMD ["python", "server.py"]