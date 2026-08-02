"""Resolve the preferred preview host for Tailscale-backed local previews."""

from __future__ import annotations

import os
import ipaddress
import socket
import subprocess
from collections.abc import Callable, Iterable, Mapping


ENV_TAILSCALE_IP = "HTML_REVIEW_WORKBENCH_TAILSCALE_IP"
ENV_TAILSCALE_BIN = "HTML_REVIEW_WORKBENCH_TAILSCALE_BIN"

_RFC1918_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def detect_tailscale_ipv4(
    *,
    environ: Mapping[str, str] | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: float = 2,
) -> str | None:
    """Return the first safe Tailscale IPv4 from env override or the CLI."""

    env = os.environ if environ is None else environ
    explicit_ip = _first_valid_ipv4((env.get(ENV_TAILSCALE_IP, ""),))
    if explicit_ip is not None:
        return explicit_ip

    ifconfig_ip = _detect_tailscale_ipv4_from_ifconfig(runner=runner, timeout=timeout)
    if ifconfig_ip is not None:
        return ifconfig_ip

    tailscale_bin = env.get(ENV_TAILSCALE_BIN, "tailscale").strip()
    if not tailscale_bin:
        return None

    try:
        result = runner(
            [tailscale_bin, "ip", "-4"],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return _first_valid_ipv4(result.stdout.splitlines())


def detect_lan_ipv4s(
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: float = 2,
) -> tuple[str, ...]:
    """稼働中インターフェースのRFC1918 IPv4を重複なく返す。"""

    try:
        result = runner(
            ["ifconfig"],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        result = None
    if result is not None and result.returncode == 0:
        addresses = _valid_lan_ipv4s_from_ifconfig(result.stdout.splitlines())
        if addresses:
            return addresses

    try:
        result = runner(
            ["ip", "-o", "-4", "addr", "show", "up"],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return ()
    if result.returncode != 0:
        return ()
    return _valid_lan_ipv4s_from_ip_command(result.stdout.splitlines())


def _valid_lan_ipv4s_from_ifconfig(lines: Iterable[str]) -> tuple[str, ...]:
    addresses: list[str] = []
    candidates: list[str] = []
    active_by_flags = False
    excluded_interface = False
    interface_status: str | None = None

    def finish_interface() -> None:
        if (
            active_by_flags
            and not excluded_interface
            and (interface_status is None or interface_status == "active")
        ):
            for candidate in candidates:
                _append_lan_ipv4(addresses, candidate)

    for line in lines:
        if line and not line[0].isspace():
            finish_interface()
            interface, _, details = line.partition(":")
            flags = details.partition("<")[2].partition(">")[0].split(",")
            active_by_flags = "UP" in flags and ("RUNNING" in flags or "LOWER_UP" in flags)
            excluded_interface = interface.startswith(("lo", "utun", "tailscale"))
            interface_status = None
            candidates = []
            continue
        fields = line.strip().split()
        if len(fields) >= 2 and fields[0] == "status:":
            interface_status = fields[1].lower()
            continue
        if "inet" not in fields:
            continue
        index = fields.index("inet")
        if index + 1 < len(fields):
            candidates.append(fields[index + 1])
    finish_interface()
    return tuple(addresses)


def _valid_lan_ipv4s_from_ip_command(lines: Iterable[str]) -> tuple[str, ...]:
    addresses: list[str] = []
    for line in lines:
        fields = line.strip().split()
        if len(fields) < 4 or fields[2] != "inet":
            continue
        interface = fields[1]
        if interface.startswith(("lo", "utun", "tailscale")):
            continue
        _append_lan_ipv4(addresses, fields[3].partition("/")[0])
    return tuple(addresses)


def _append_lan_ipv4(addresses: list[str], candidate: str) -> None:
    if not is_rfc1918_lan_ipv4(candidate):
        return
    try:
        address = ipaddress.IPv4Address(candidate)
    except ipaddress.AddressValueError:
        return
    normalized = str(address)
    if normalized not in addresses:
        addresses.append(normalized)


def is_rfc1918_lan_ipv4(candidate: str) -> bool:
    """明示的なRFC1918 unicast IPv4だけを許可する。"""

    try:
        address = ipaddress.IPv4Address(candidate)
    except ipaddress.AddressValueError:
        return False
    return any(address in network for network in _RFC1918_NETWORKS)


def _detect_tailscale_ipv4_from_ifconfig(
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: float = 2,
) -> str | None:
    try:
        result = runner(
            ["ifconfig"],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return _first_valid_tailscale_ipv4_from_ifconfig(result.stdout.splitlines())


def _first_valid_tailscale_ipv4_from_ifconfig(lines: Iterable[str]) -> str | None:
    for line in lines:
        fields = line.strip().split()
        for index, field in enumerate(fields):
            if field == "inet" and index + 1 < len(fields):
                candidate = fields[index + 1]
                if _is_safe_tailscale_ipv4(candidate):
                    return candidate
    return None


def _first_valid_ipv4(lines: Iterable[str]) -> str | None:
    for line in lines:
        candidate = line.strip()
        if _is_safe_ipv4(candidate):
            return candidate
    return None


def _is_safe_ipv4(candidate: str) -> bool:
    if not candidate or candidate == "0.0.0.0":
        return False
    try:
        socket.inet_aton(candidate)
    except OSError:
        return False
    return candidate.count(".") == 3


def _is_safe_tailscale_ipv4(candidate: str) -> bool:
    if not _is_safe_ipv4(candidate):
        return False
    octets = candidate.split(".")
    return octets[0] == "100" and 64 <= int(octets[1]) <= 127


def main() -> int:
    ip_address = detect_tailscale_ipv4()
    if ip_address is not None:
        print(ip_address)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
