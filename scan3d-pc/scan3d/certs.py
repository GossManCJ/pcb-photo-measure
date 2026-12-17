"""Self-signed HTTPS certificate for the PC, so the phone camera works on the home Wi-Fi (browsers only allow cameras on https)."""
import datetime, ipaddress, os


def make_cert(dirpath, ip):
    cert, key = os.path.join(dirpath, "scan3d_cert.pem"), os.path.join(dirpath, "scan3d_key.pem")
    tag = os.path.join(dirpath, "scan3d_cert.ip")
    if os.path.isfile(cert) and os.path.isfile(key) and os.path.isfile(tag) and open(tag).read() == ip: return cert, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Scan3D")])
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    if ip: san.append(x509.IPAddress(ipaddress.ip_address(ip)))
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=825))
         .add_extension(x509.SubjectAlternativeName(san), False).add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
         .sign(k, hashes.SHA256()))
    open(cert, "wb").write(c.public_bytes(serialization.Encoding.PEM))
    open(key, "wb").write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    open(tag, "w").write(ip); return cert, key
