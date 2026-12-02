from __future__ import annotations

from base64 import b64encode
import ctypes
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import ssl
from stat import FILE_ATTRIBUTE_REPARSE_POINT, S_ISDIR, S_ISREG
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from coc_runner.api.lan_investigator_access import private_ipv4
from coc_runner.lan_player_runtime import validate_player_tls


# Windows PowerShell 5.1 uses .NET Framework. Generate in memory, not in a
# certificate or key store. Only the new directory is given a restrictive ACL.
_CREATE_CERTIFICATE = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$ip = [Net.IPAddress]::Parse($env:COC_PLAYER_CERT_IP)
if ($ip.AddressFamily -ne [Net.Sockets.AddressFamily]::InterNetwork) { exit 1 }
$folder = [IO.Directory]::GetCurrentDirectory()
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = [Security.AccessControl.DirectorySecurity]::new()
$acl.SetOwner($owner)
$acl.SetAccessRuleProtection($true, $false)
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
    $owner, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
[IO.Directory]::SetAccessControl($folder, $acl)
$key = [Security.Cryptography.RSACng]::new(2048)
try {
    if (-not $key.Key.IsEphemeral) { exit 1 }
    $name = [Security.Cryptography.X509Certificates.X500DistinguishedName]::new('CN=CoC Runner LAN')
    $request = [Security.Cryptography.X509Certificates.CertificateRequest]::new(
        $name, $key, [Security.Cryptography.HashAlgorithmName]::SHA256,
        [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    $san = [Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
    $san.AddIpAddress($ip)
    $request.CertificateExtensions.Add($san.Build())
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new(
        $false, $false, 0, $true))
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new(
        'DigitalSignature,KeyEncipherment', $true))
    $oid = [Security.Cryptography.OidCollection]::new()
    $null = $oid.Add([Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.1'))
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($oid, $true))
    $now = [DateTimeOffset]::UtcNow
    $certificate = $request.CreateSelfSigned($now.AddMinutes(-5), $now.AddDays(30))
    try {
        function Write-Pem($name, $label, [byte[]]$value) {
            $lines = [Convert]::ToBase64String($value, 'InsertLineBreaks')
            $stream = [IO.File]::Open([IO.Path]::Combine($folder, $name), 'CreateNew', 'Write', 'None')
            try {
                $data = [Text.Encoding]::ASCII.GetBytes("-----BEGIN $label-----`r`n$lines`r`n-----END $label-----`r`n")
                $stream.Write($data, 0, $data.Length)
            } finally { $stream.Dispose() }
        }
        Write-Pem 'cert.pem' 'CERTIFICATE' $certificate.RawData
        Write-Pem 'key.pem' 'PRIVATE KEY' ($key.Key.Export([Security.Cryptography.CngKeyBlobFormat]::Pkcs8PrivateBlob))
    } finally { $certificate.Dispose() }
} finally { $key.Dispose() }
"""
_CHECK_KEY_ACCESS = r"""
$ErrorActionPreference = 'Stop'
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$directory = [IO.Directory]::GetAccessControl([IO.Directory]::GetCurrentDirectory())
$key = [IO.File]::GetAccessControl('key.pem')
if (-not $directory.AreAccessRulesProtected) { exit 1 }
foreach ($acl in @($directory, $key)) {
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]) -ne $owner) { exit 1 }
    $rules = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    if ($rules.Count -ne 1 -or $rules[0].IdentityReference -ne $owner -or
        $rules[0].AccessControlType -ne [Security.AccessControl.AccessControlType]::Allow) { exit 1 }
}
"""
_STORAGE_ERROR = "本机证书目录无法安全使用。请使用当前用户可写的 Windows 本地目录，或选择已有证书。"
_ACCESS_ERROR = "旧私钥的权限不是当前 Windows 用户独占，不能复用。请改用本机专用目录或选择你自己管理的证书。"


class PlayerCertificateRenewalRequired(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class LocalPlayerCertificate:
    certificate: Path
    key: Path
    public_der: bytes

    @property
    def fingerprint(self) -> str:
        return sha256(self.public_der).hexdigest().upper()

    def export_public(self, target: Path) -> None:
        with target.open("xb") as output:
            output.write(self.public_der)


def _checked(path: Path, *, folder: bool) -> None:
    info = path.lstat()
    expected_kind = S_ISDIR(info.st_mode) if folder else S_ISREG(info.st_mode) and info.st_nlink == 1
    if (getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT or path.resolve() != path
            or not expected_kind):
        raise ValueError(_STORAGE_ERROR)


def _powershell() -> Path:
    path = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(path, len(path))
    if not 0 < length < len(path):
        raise OSError("Windows system directory not found")
    return Path(path.value) / "WindowsPowerShell/v1.0/powershell.exe"


def _require_local_drive(path: Path) -> None:
    if os.name == "nt" and (path.drive.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3}):
        raise ValueError("不能在网络共享或非本地磁盘保存玩家入口私钥。请改用本机目录，或选择已有证书。")


def _run_windows_script(script: str, directory: Path, host: str | None = None) -> None:
    encoded = b64encode(script.encode("utf-16-le")).decode("ascii")
    env = os.environ.copy()
    if host is not None:
        env["COC_PLAYER_CERT_IP"] = host
    subprocess.run(
        [str(_powershell()), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        check=True, timeout=15, cwd=directory, creationflags=subprocess.CREATE_NO_WINDOW, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _generate(stage: Path, host: str) -> None:
    if os.name != "nt":
        raise ValueError("本机证书生成目前只支持 Windows；可手工选择已有的证书和私钥。")
    try:
        _run_windows_script(_CREATE_CERTIFICATE, stage, host)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("未能安全生成本机证书。可选择已有的证书和私钥；没有修改系统信任。") from exc


def _require_private_key_access(directory: Path) -> None:
    if os.name != "nt":
        return
    try:
        _run_windows_script(_CHECK_KEY_ACCESS, directory)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(_ACCESS_ERROR) from exc


def _load(directory: Path, host: str) -> LocalPlayerCertificate:
    _checked(directory, folder=True)
    certificate, key = directory / "cert.pem", directory / "key.pem"
    for file in (certificate, key):
        _checked(file, folder=False)
    if not 0 < certificate.stat().st_size < 16_384:
        raise ValueError(_STORAGE_ERROR)
    validate_player_tls(certificate, key, host=host)
    try:
        public_der = ssl.PEM_cert_to_DER_cert(certificate.read_text(encoding="ascii"))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(_STORAGE_ERROR) from exc
    return LocalPlayerCertificate(certificate, key, public_der)


def prepare_local_player_certificate(local_data: Path, host: str, *, renew: bool = False) -> LocalPlayerCertificate:
    """Reuse an address-bound certificate; replace only on explicit confirmation."""
    host = str(private_ipv4(host))
    local_data = local_data.absolute()
    _require_local_drive(local_data)
    try:
        _checked(local_data, folder=True)
        storage = local_data / "player-tls"
        storage.mkdir(exist_ok=True)
        _checked(storage, folder=True)
        current = storage / host
        exists = os.path.lexists(current)
        if exists:
            _checked(current, folder=True)
            for name in ("cert.pem", "key.pem"):
                if os.path.lexists(current / name):
                    _checked(current / name, folder=False)
            if (current / "key.pem").is_file():
                _require_private_key_access(current)
            try:
                return _load(current, host)
            except (OSError, ValueError) as exc:
                if not renew:
                    raise PlayerCertificateRenewalRequired("保存的本机证书已无法使用。替换后，玩家需要重新核对并信任新证书。") from exc
        with TemporaryDirectory(prefix=".t-", dir=storage) as temporary:
            stage = Path(temporary) / "id"
            stage.mkdir()
            _generate(stage, host)
            generated = _load(stage, host)
            _require_private_key_access(stage)
            # Rename the complete pair together. Never overwrite the previous identity.
            if exists:
                retired = storage / ("old-" + uuid4().hex[:12])
                current.rename(retired)
                try:
                    stage.rename(current)
                except OSError:
                    if not os.path.lexists(current):
                        retired.rename(current)
                    raise
            else:
                stage.rename(current)
            return LocalPlayerCertificate(current / "cert.pem", current / "key.pem", generated.public_der)
    except OSError as exc:
        raise ValueError(_STORAGE_ERROR) from exc
