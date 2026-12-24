"""Ways to take one thing away from a program without changing its code.

Every removal here works by changing the environment a program starts with.
"""

from dataclasses import dataclass, field
from pathlib import Path

# TLS signature algorithms OpenSSL may use, grouped by the key type they need.
SIGNATURES = {
    "RSA": ["RSA-PSS+SHA256", "RSA-PSS+SHA384", "RSA-PSS+SHA512", "RSA+SHA256", "RSA+SHA384", "RSA+SHA512"],
    "ECDSA": ["ECDSA+SHA256", "ECDSA+SHA384", "ECDSA+SHA512"],
    "EdDSA": ["ed25519", "ed448"],
}

OPENSSL_CONFIG = """openssl_conf = pullpin
[pullpin]
ssl_conf = tls
[tls]
system_default = allowed
[allowed]
SignatureAlgorithms = {algorithms}
"""


class UnsupportedRemoval(ValueError):
    pass


@dataclass(frozen=True)
class Removal:
    name: str
    unset: tuple[str, ...] = ()
    set: dict[str, str] = field(default_factory=dict)
    applies_to: tuple[str, ...] = ()  # empty means everything
    self_proving: bool = False
    proof: list[str] | None = None

    def covers(self, program: str) -> bool:
        return not self.applies_to or program in self.applies_to

    def apply(self, env: dict[str, str]) -> dict[str, str]:
        return {key: value for key, value in env.items() if key not in self.unset} | self.set


def build_removal(spec: dict, folder: Path) -> Removal:
    """Turn one [[removal]] block of a drill file into a Removal."""
    common = {
        "name": spec["name"],
        "applies_to": tuple(spec.get("applies_to", ())),
        "proof": spec.get("proof"),
    }
    if spec["kind"] == "secret":
        # We build the environment ourselves, so the variable is certainly gone.
        return Removal(unset=(spec["variable"],), self_proving=True, **common)
    if spec["kind"] == "tls-signature":
        config = write_openssl_config(spec["algorithm"], folder)
        return Removal(set={"OPENSSL_CONF": str(config)}, **common)
    raise UnsupportedRemoval(f"unknown kind of removal: {spec['kind']}")


def write_openssl_config(algorithm: str, folder: Path) -> Path:
    if algorithm not in SIGNATURES:
        raise UnsupportedRemoval(f"can't remove {algorithm}; choose from {', '.join(SIGNATURES)}")
    kept = [name for family, names in SIGNATURES.items() if family != algorithm for name in names]
    path = folder / f"without-{algorithm}.cnf"
    path.write_text(OPENSSL_CONFIG.format(algorithms=":".join(kept)))
    return path
