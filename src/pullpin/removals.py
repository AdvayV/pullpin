"""Ways to take one thing away from a program without changing its code.

A removal changes the environment a program starts with, deletes a file from the test
copy's world, or tells the relay in front of an agent's tools to take one away. It never
touches the original.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# TLS signature algorithms OpenSSL may use, grouped by the key type they need.
SIGNATURES = {
    "RSA": ["RSA-PSS+SHA256", "RSA-PSS+SHA384", "RSA-PSS+SHA512", "RSA+SHA256", "RSA+SHA384", "RSA+SHA512"],
    "ECDSA": ["ECDSA+SHA256", "ECDSA+SHA384", "ECDSA+SHA512"],
    "EdDSA": ["ed25519", "ed448"],
}

# Node carries its own OpenSSL and only reads the section called nodejs_conf.
OPENSSL_CONFIG = """openssl_conf = pullpin
nodejs_conf = pullpin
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
    delete: tuple[str, ...] = ()  # files, relative to the world
    applies_to: tuple[str, ...] = ()  # empty means everything
    self_proving: bool = False
    evidence: str | None = None  # a file that appears in the world once the removal has happened
    proof: list[str] | None = None
    prevents: list[str] | None = None  # asks whether the result this should stop stayed away

    def covers(self, program: str) -> bool:
        return not self.applies_to or program in self.applies_to

    def apply(self, env: dict[str, str]) -> dict[str, str]:
        return {key: value for key, value in env.items() if key not in self.unset} | self.set

    def alter(self, world: Path) -> None:
        """Delete this removal's files from one world, and from nowhere else."""
        for path in self.delete:
            target = world / path
            if not target.parent.resolve().is_relative_to(world.resolve()):
                raise UnsupportedRemoval(f"{path} leads outside the test copy")
            if not target.is_file():
                raise UnsupportedRemoval(f"can't remove {path}: there is no such file in the test copy")
            target.unlink()


def build_removal(spec: dict, folder: Path) -> Removal:
    """Turn one [[removal]] block of a drill file into a Removal."""
    common = {
        "name": spec["name"],
        "applies_to": tuple(spec.get("applies_to", ())),
        "proof": spec.get("proof"),
        "prevents": spec.get("prevents"),
    }
    if spec["kind"] == "secret":
        # We build the environment ourselves, so the variable is certainly gone.
        return Removal(unset=(spec["variable"],), self_proving=True, **common)
    if spec["kind"] == "tls-signature":
        config = write_openssl_config(spec["algorithm"], folder)
        return Removal(set={"OPENSSL_CONF": str(config)}, **common)
    if spec["kind"] == "tool":
        rule = {key: spec[key] for key in ("server", "tool", "how")}
        if rule["how"] not in ("hidden", "refused"):
            raise UnsupportedRemoval(f"a tool can be hidden or refused, not {rule['how']}")
        if "use" in spec:
            if rule["how"] != "refused":
                raise UnsupportedRemoval("a single use can only be refused, not hidden")
            rule["use"] = spec["use"]
        # The relay knows whether the server really has this tool, so it provides the evidence.
        return Removal(set={"PULLPIN_RULES": json.dumps([rule])}, evidence=f"{rule['server']}.removed", self_proving=True, **common)
    if spec["kind"] == "limit":
        limit = {key: spec[key] for key in ("most", "only") if key in spec}
        if len(limit) != 1:
            raise UnsupportedRemoval("a limit needs either most or only")
        rule = {key: spec[key] for key in ("server", "tool", "input")} | {"how": "limited"} | limit
        return Removal(set={"PULLPIN_RULES": json.dumps([rule])}, evidence=f"{rule['server']}.removed", self_proving=True, **common)
    if spec["kind"] == "file":
        path = PurePosixPath(spec["path"])
        if path.is_absolute() or ".." in path.parts:
            raise UnsupportedRemoval(f"{path} must be inside the test copy")
        if common["applies_to"]:
            raise UnsupportedRemoval("a file is gone for every program, so applies_to can't be used")
        return Removal(delete=(str(path),), self_proving=True, **common)
    raise UnsupportedRemoval(f"unknown kind of removal: {spec['kind']}")


def write_openssl_config(algorithm: str, folder: Path) -> Path:
    if algorithm not in SIGNATURES:
        raise UnsupportedRemoval(f"can't remove {algorithm}; choose from {', '.join(SIGNATURES)}")
    kept = [name for family, names in SIGNATURES.items() if family != algorithm for name in names]
    path = folder / f"without-{algorithm}.cnf"
    path.write_text(OPENSSL_CONFIG.format(algorithms=":".join(kept)))
    return path
