#!/usr/bin/env python3
"""Create a local test CA and a 30-day LAN HTTPS certificate; installs no trust."""
import argparse
import ipaddress
import os
from pathlib import Path
import secrets
import shutil
import subprocess


def openssl(*arguments):
    return subprocess.run(
        ["openssl", *map(str, arguments)], check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", required=True, help="This computer's LAN IP address")
    arguments = parser.parse_args()
    lan_ip = str(ipaddress.ip_address(arguments.ip))
    root = Path(__file__).resolve().parents[1]
    private = root / ".local" / "https"
    os.umask(0o077)
    private.mkdir(parents=True, exist_ok=True)
    private.chmod(0o700)
    ca_key, ca_cert = private / "ca.key", private / "ca.crt"
    if ca_key.exists() != ca_cert.exists():
        raise SystemExit("Incomplete local CA; inspect .local/https before continuing.")
    if not ca_cert.exists():
        openssl(
            "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "30",
            "-subj", "/CN=Tawjih LAN Test CA/O=Tawjih local development",
            "-keyout", ca_key, "-out", ca_cert,
            "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-addext", "subjectKeyIdentifier=hash",
        )
    else:
        openssl("x509", "-in", ca_cert, "-checkend", "0", "-noout")
    ca_key.chmod(0o600)
    server_key, server_cert = private / "server.key", private / "server.crt"
    if not server_key.exists():
        openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", server_key)
    server_key.chmod(0o600)
    csr = private / "server.csr"
    openssl("req", "-new", "-key", server_key, "-subj", "/CN=Tawjih LAN", "-out", csr)
    extensions = private / "server.ext"
    extensions.write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        f"subjectAltName=IP:{lan_ip},IP:127.0.0.1,DNS:localhost\n"
        "subjectKeyIdentifier=hash\n"
        "authorityKeyIdentifier=keyid,issuer\n"
    )
    openssl(
        "x509", "-req", "-in", csr, "-CA", ca_cert, "-CAkey", ca_key,
        "-set_serial", "0x" + secrets.token_hex(16), "-days", "30", "-sha256",
        "-extfile", extensions, "-out", server_cert,
    )
    openssl("verify", "-CAfile", ca_cert, "-verify_ip", lan_ip, server_cert)
    public_certificate = root / "tawjih" / "public" / "tawjih-lan-ca.crt"
    shutil.copyfile(ca_cert, public_certificate)
    public_certificate.chmod(0o644)
    print(f"Certificate download: http://{lan_ip}:5173/tawjih-lan-ca.crt")
    print(f"HTTPS app: https://{lan_ip}:5443/#/assistant")
    print(openssl("x509", "-in", ca_cert, "-noout", "-fingerprint", "-sha256"))
    print("No certificate was added to any device's trust store. Install only the public CA certificate on the test phone.")


if __name__ == "__main__":
    main()
