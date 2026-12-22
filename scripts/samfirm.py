#!/usr/bin/env python3
"""
Samsung FUS (Firmware Update Server) client - stdlib only.

Pulls official SM-G998B (Galaxy S21 Ultra Exynos) firmware straight from
Samsung's OTA/FUS servers, decrypts it and unpacks the tar.md5 payloads.

Protocol re-implemented from topjohnwu/samloader-rs (Apache-2.0), which is the
maintained 2026 version of the FUS protocol ("SMART 2.0").  AES is delegated
to the openssl CLI so no third-party Python packages are required.

Usage:
  ./samfirm.py check -m SM-G998B -r DBT
  ./samfirm.py info  -m SM-G998B -r DBT [-v VERSION]
  ./samfirm.py dl    -m SM-G998B -r DBT [-v VERSION] -o /path/outdir
"""

import argparse
import hashlib
import http.cookiejar
import os
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FUS_HOST = "https://neofussvr.sslcs.cdngc.net"
CLOUD_HOST = "http://cloud-neofussvr.samsungmobile.com"
FOTA_HOST = "https://fota-cloud-dn.ospserver.net"
USER_AGENT = "SMART 2.0"

# 16 byte AES-128 key used to sign the FUS nonce (from samloader-rs).
AUTH_AES_KEY = bytes([
    0x42, 0x2e, 0x73, 0x73, 0x36, 0x17, 0xae, 0x2b,
    0x19, 0x89, 0x40, 0xfd, 0x4e, 0x32, 0xb0, 0xa5,
])


# --------------------------------------------------------------------------
# openssl backed AES helpers
# --------------------------------------------------------------------------
def _openssl(args, data):
    p = subprocess.run(["openssl", "enc"] + args, input=data,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("openssl failed: " + p.stderr.decode(errors="replace"))
    return p.stdout


def aes_128_ecb_encrypt_block(data: bytes) -> bytes:
    return _openssl(["-aes-128-ecb", "-e", "-nopad", "-K", AUTH_AES_KEY.hex()], data)


def aes_128_ecb_decrypt_file(src: str, dst: str, key: bytes):
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        p = subprocess.run(
            ["openssl", "enc", "-aes-128-ecb", "-d", "-K", key.hex()],
            stdin=fin, stdout=fout, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("openssl failed: " + p.stderr.decode(errors="replace"))


# --------------------------------------------------------------------------
# FUS helpers
# --------------------------------------------------------------------------
def signature_for_nonce(nonce: str) -> str:
    """signature = hex(AES128-ECB(nonce[0:16] padded with '0' to 16 bytes))"""
    block = (nonce[:16].encode() + b"0" * 16)[:16]
    return aes_128_ecb_encrypt_block(block).hex()


def logic_check(inp: str, nonce: str) -> str:
    out = []
    for c in nonce:
        i = ord(c) & 0xF
        out.append(inp[i] if i < len(inp) else ".")
    return "".join(out)


def normalize_version(v: str) -> str:
    parts = v.split("/")
    if len(parts) == 3:
        parts.append(parts[0])
    if len(parts) >= 3 and parts[2] == "":
        parts[2] = parts[0]
    return "/".join(parts)


def latest_version(model, region):
    url = "%s/firmware/%s/%s/version.xml" % (FOTA_HOST, region, model)
    req = urllib.request.Request(url, headers={"User-Agent": "Kies2.0_FUS"})
    with urllib.request.urlopen(req, timeout=60) as r:
        root = ET.fromstring(r.read())
    node = root.find(".//latest")
    if node is None or not node.text:
        raise RuntimeError("no firmware published for %s/%s" % (model, region))
    return normalize_version(node.text.strip())


class FUSClient:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))
        self.nonce = ""
        self.signature = ""
        self._generate_nonce()

    def _auth_header(self):
        return ('FUS nonce="%s", signature="%s", nc="", type="", '
                'realm="", newauth="1"' % (self.nonce, self.signature))

    def _post(self, path, data: str):
        if isinstance(data, str):
            data = data.encode()
        req = urllib.request.Request(
            FUS_HOST + "/" + path, data=data,
            headers={"Authorization": self._auth_header(),
                     "User-Agent": USER_AGENT})
        with self.opener.open(req, timeout=120) as r:
            header_nonce = r.headers.get("nonce")
            body = r.read()
        if header_nonce:
            self.nonce = header_nonce
            self.signature = signature_for_nonce(header_nonce)
        return body.decode(errors="replace")

    def _generate_nonce(self):
        self._post("NF_SmartDownloadGenerateNonce.do", "")

    def binary_inform(self, model, region, version):
        xml = _binary_inform_xml(model, region, version, self.nonce)
        body = self._post("NF_SmartDownloadBinaryInform.do", xml)
        return _parse_binary_inform(body)

    def binary_init(self, info):
        xml = _binary_init_xml(info["filename"], self.nonce,
                               info["version"], info["model_type"], info["region"])
        self._post("NF_SmartDownloadBinaryInitForMass.do", xml)

    def download(self, info, out, resume=False):
        url = "%s/NF_SmartDownloadBinaryForMass.do?file=%s%s" % (
            CLOUD_HOST, info["path"], info["filename"])
        req = urllib.request.Request(
            url, headers={"Authorization": self._auth_header(),
                          "User-Agent": USER_AGENT})
        start = os.path.getsize(out) if resume and os.path.exists(out) else 0
        if start:
            req.add_header("Range", "bytes=%d-" % start)
        with self.opener.open(req, timeout=600) as r, open(out, "ab" if start else "wb") as f:
            total = int(r.headers.get("Content-Length", 0)) + start
            done = start
            last = -1
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    if pct >= last + 2:
                        last = pct
                        print("  %5.1f%%  %d/%d MB" % (pct, done >> 20, total >> 20), flush=True)
            print("  downloaded %d MB" % (done >> 20))


# --------------------------------------------------------------------------
# FUS XML
# --------------------------------------------------------------------------
def _binary_inform_xml(model, region, version, nonce):
    return (
        '<FUSMsg>\n'
        '<FUSHdr><ProtoVer>1.0</ProtoVer><SessionID>0</SessionID><MsgID>1</MsgID></FUSHdr>\n'
        '<FUSBody>\n<Put>\n<CmdID>1</CmdID>\n'
        '<ACCESS_MODE><Data>1</Data></ACCESS_MODE>\n'
        '<BINARY_NATURE><Data>1</Data></BINARY_NATURE>\n'
        '<REQUEST_TYPE><Data>2</Data></REQUEST_TYPE>\n'
        '<LOGIC_CHECK><Data>%s</Data></LOGIC_CHECK>\n'
        '<BINARY_SW_VERSION><Data>%s</Data></BINARY_SW_VERSION>\n'
        '<BINARY_LOCAL_CODE><Data>%s</Data></BINARY_LOCAL_CODE>\n'
        '<BINARY_MODEL_NAME><Data>%s</Data></BINARY_MODEL_NAME>\n'
        '</Put>\n<Get>\n<CmdID>2</CmdID>\n'
        '<BINARY_SW_VERSION></BINARY_SW_VERSION>\n</Get>\n</FUSBody>\n</FUSMsg>'
        % (logic_check(version, nonce), version, region, model))


def _binary_init_xml(filename, nonce, version, model_type, region):
    n = len(filename)
    check_input = filename[max(0, n - 25):n - 9]
    return (
        '<FUSMsg>\n'
        '<FUSHdr><ProtoVer>1.0</ProtoVer><SessionID>0</SessionID><MsgID>1</MsgID></FUSHdr>\n'
        '<FUSBody>\n<Put>\n'
        '<BINARY_NAME><Data>%s</Data></BINARY_NAME>\n'
        '<BINARY_SW_VERSION><Data>%s</Data></BINARY_SW_VERSION>\n'
        '<DEVICE_LOCAL_CODE><Data>%s</Data></DEVICE_LOCAL_CODE>\n'
        '<DEVICE_MODEL_TYPE><Data>%s</Data></DEVICE_MODEL_TYPE>\n'
        '<LOGIC_CHECK><Data>%s</Data></LOGIC_CHECK>\n'
        '</Put>\n</FUSBody>\n</FUSMsg>'
        % (filename, version, region, model_type,
           logic_check(check_input, nonce)))


def _parse_binary_inform(xml):
    root = ET.fromstring(xml)

    def status():
        n = root.find("./FUSBody/Results/Status")
        return n.text if n is not None else None

    st = status()
    if st not in (None, "200", "S00"):
        raise RuntimeError("FUS status %s" % st)

    kv = {}

    def walk(node):
        for child in node:
            if child.tag == "Data" and child.text:
                kv[node.tag] = child.text
            walk(child)

    walk(root)

    def pick(*names):
        for n in names:
            if kv.get(n):
                return kv[n]
        return None

    fw = pick("BINARY_SW_VERSION", "LATEST_FW_VERSION")
    filename = pick("BINARY_NAME")
    region = pick("BINARY_LOCAL_CODE", "DEVICE_LOCAL_CODE")
    path = pick("MODEL_PATH") or ""
    size = int(pick("BINARY_BYTE_SIZE") or 0)
    model_type = pick("DEVICE_MODEL_TYPE") or ""
    if not (fw and filename and region):
        raise RuntimeError("incomplete BinaryInform response:\n" + xml[:2000])

    if filename.endswith(".enc2"):
        model = pick("BINARY_MODEL_NAME", "DEVICE_MODEL_NAME") or filename.split("_")[0]
        key = hashlib.md5(("%s:%s:%s" % (region, model, fw)).encode()).digest()
    else:
        logic_val = pick("LOGIC_VALUE_FACTORY", "LOGIC_VALUE_HOME")
        key = hashlib.md5(logic_check(fw, logic_val).encode()).digest()

    return {"version": fw, "filename": filename, "path": path, "size": size,
            "model_type": model_type, "region": region, "key": key}


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "info", "dl"])
    ap.add_argument("-m", "--model", default="SM-G998B")
    ap.add_argument("-r", "--region", default="DBT")
    ap.add_argument("-v", "--version")
    ap.add_argument("-o", "--outdir", default=".")
    ap.add_argument("--no-decrypt", action="store_true")
    a = ap.parse_args()

    ver = normalize_version(a.version) if a.version else latest_version(a.model, a.region)
    if a.cmd == "check":
        print(ver)
        return

    client = FUSClient()
    info = client.binary_inform(a.model, a.region, ver)
    print("version :", info["version"])
    print("filename:", info["filename"])
    print("path    :", info["path"])
    print("size    : %.2f GiB" % (info["size"] / 2**30))
    if a.cmd == "info":
        return

    os.makedirs(a.outdir, exist_ok=True)
    enc = os.path.join(a.outdir, info["filename"])
    client.binary_init(info)
    print("downloading ->", enc)
    client.download(info, enc, resume=True)

    if a.no_decrypt:
        return
    dec = os.path.join(a.outdir, info["filename"].replace(".enc4", "").replace(".enc2", "") + ".zip")
    print("decrypting  ->", dec)
    aes_128_ecb_decrypt_file(enc, dec, info["key"])
    print("done:", dec)


if __name__ == "__main__":
    main()
