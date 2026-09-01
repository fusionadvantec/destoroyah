FROM kalilinux/kali-rolling:latest
ENV DEBIAN_FRONTEND=noninteractive

# ติดตั้งเฉพาะ tools จำเป็น — ตัด seclists ออก (ใหญ่เกิน 1GB ไม่จำเป็นสำหรับ demo)
RUN apt-get update && apt-get install -y --no-install-recommends \
    unzip \
    nmap \
    nikto \
    gobuster \
    sqlmap \
    whatweb \
    dnsrecon \
    curl \
    wget \
    python3 \
    python3-pip \
    dirb \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# RUN wget -O /tmp/subfinder.zip \
#     https://github.com/projectdiscovery/subfinder/releases/latest/download/subfinder_2.15.0_linux_amd64.zip \
#     unzip /tmp/subfinder.zip -d /tmp/subfinder \
#     && mv /tmp/subfinder/subfinder /usr/local/bin/subfinder \
#     && chmod +x /usr/local/bin/subfinder \
#     && rm -rf /tmp/subfinder /tmp/subfinder.zip \
#     && subfinder -version
# wordlist เล็กๆ ที่มาพร้อม dirb (ไม่ต้อง download เพิ่ม)
# อยู่ที่ /usr/share/dirb/wordlists/common.txt

COPY run_tool.sh /usr/local/bin/run_tool
RUN chmod +x /usr/local/bin/run_tool

CMD ["tail", "-f", "/dev/null"]
