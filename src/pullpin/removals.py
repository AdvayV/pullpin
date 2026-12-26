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
    "RSA": ["RSA-PSS+SHA256", "RSA-PSS+SHA384", "RSA-PSS+SHA512", "RSA+SHA256", "RSA+SHA384", "RSA+SHA512",
            "?rsa_pss_pss_sha256", "?rsa_pss_pss_sha384", "?rsa_pss_pss_sha512"],  # ? means: skip it if you don't know it
    "ECDSA": ["ECDSA+SHA256", "ECDSA+SHA384", "ECDSA+SHA512", "?ecdsa_brainpoolP256r1tls13_sha256", "?ecdsa_brainpoolP384r1tls13_sha384",
              "?ecdsa_brainpoolP512r1tls13_sha512",  # OpenSSL 3.2 and 3.3 call the same three:
              "?ecdsa_brainpoolP256r1_sha256", "?ecdsa_brainpoolP384r1_sha384", "?ecdsa_brainpoolP512r1_sha512"],
    "EdDSA": ["ed25519", "ed448"],
    "ML-DSA": ["?mldsa44", "?mldsa65", "?mldsa87"],
}

# Node carries its own OpenSSL and only reads the section called nodejs_conf.
OPENSSL_CONFIG = """openssl_conf = pullpin
nodejs_conf = pullpin
[pullpin]
ssl_conf = tls
[tls]
system_default = allowed
[allowed]
{line}
"""

# Java has its own settings: the same removals, written the way Java wants them.
JAVA_SIGNATURES = {"RSA": "RSA, RSASSA-PSS", "ECDSA": "ECDSA", "EdDSA": "EdDSA, Ed25519, Ed448", "ML-DSA": "ML-DSA"}
# These lists replace Java's own, so they start with everything Java 27 refuses by itself.
JAVA_CONFIG = """jdk.tls.disabledAlgorithms=SSLv3, TLSv1, TLSv1.1, DTLSv1.0, RC4, DES, MD5withRSA, DH keySize < 1024, \
EC keySize < 224, 3DES_EDE_CBC, anon, NULL, ECDH, TLS_RSA_*, {algorithms}
jdk.certpath.disabledAlgorithms=MD2, MD5, SHA1 jdkCA & usage TLSServer, RSA keySize < 1024, DSA keySize < 1024, \
EC keySize < 224, SHA1 usage SignedJAR & denyAfter 2019-01-01, {algorithms}
"""
CLASSIC_GROUPS = {"openssl": "X25519:P-256:P-384:P-521", "java": "x25519,secp256r1,secp384r1,secp521r1"}


# Variables that hold several settings, and what stands between them. Ours is added to what is there.
JOINED = {"JAVA_TOOL_OPTIONS": " ", "GODEBUG": ","}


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
    proves: tuple[str, ...] = ()  # the programs that the proof speaks for
    prevents: list[str] | None = None  # asks whether the result this should stop stayed away

    def covers(self, program: str) -> bool:
        return not self.applies_to or program in self.applies_to

    def is_shown_for(self, task: str) -> bool:
        """Does the proof show that this task feels the removal? If the task keeps everything, a server of its must feel it."""
        if self.self_proving:
            return True
        return task in self.proves if self.covers(task) else any(map(self.covers, self.proves))

    def apply(self, env: dict[str, str]) -> dict[str, str]:
        kept = {key: value for key, value in env.items() if key not in self.unset}
        ours = {key: f"{kept[key]}{JOINED[key]}{value}" if kept.get(key) and key in JOINED else value for key, value in self.set.items()}
        return kept | ours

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
    try:
        return build(spec, folder)
    except KeyError as missing:
        raise UnsupportedRemoval(f"removal '{spec['name']}' is missing the field {missing}") from missing


def build(spec: dict, folder: Path) -> Removal:
    common = {
        "name": spec["name"],
        "applies_to": tuple(spec.get("applies_to", ())),
        "proof": spec.get("proof"),
        "proves": tuple(spec.get("proves", ())),
        "prevents": spec.get("prevents"),
    }
    if spec["kind"] == "secret":
        # We build the environment ourselves, so the variable is certainly gone.
        return Removal(unset=(spec["variable"],), self_proving=True, **common)
    if spec["kind"] == "tls-signature":
        config = write_openssl_config(spec["algorithm"], folder)
        java = folder / f"without-{spec['algorithm']}.java"
        java.write_text(JAVA_CONFIG.format(algorithms=JAVA_SIGNATURES[spec["algorithm"]]))
        return Removal(set={"OPENSSL_CONF": str(config), "JAVA_TOOL_OPTIONS": f"-Djava.security.properties={java}"}, **common)
    if spec["kind"] == "post-quantum":
        config = folder / "without-post-quantum.cnf"
        config.write_text(OPENSSL_CONFIG.format(line=f"Groups = {CLASSIC_GROUPS['openssl']}"))
        return Removal(set={"OPENSSL_CONF": str(config), "GODEBUG": "tlsmlkem=0",
                            "JAVA_TOOL_OPTIONS": f"-Djdk.tls.namedGroups={CLASSIC_GROUPS['java']}"}, **common)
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
        if "least" in spec:
            if "most" not in spec:
                raise UnsupportedRemoval("least only goes with most")
            limit["least"] = spec["least"]
        if "most" in spec and limit.get("least", 0) > spec["most"]:
            raise UnsupportedRemoval("a limit whose least is above its most allows nothing (least is 0 if you don't say)")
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
    # OpenSSL 4.1 also offers these by itself. They belong to no family here, so they stay, whichever one goes.
    kept += [f"?slhdsa_{how}_{size}" for how in ("sha2", "shake") for size in ("128s", "128f", "192s", "192f", "256s", "256f")] + ["?sm2sig_sm3"]
    # Before version 3.3, OpenSSL refuses a whole line because of one "?" or one name it doesn't know, and says nothing. The last line
    # that it can read counts: the first for 1.1.1 to 3.1, the second for 3.2, the third from 3.3 on. (It skips everything up to the dot.)
    known = [name.removeprefix("?") for name in kept if not name.startswith("?") or name.startswith("?rsa_pss_pss")]
    in_3_2 = known + [name.removeprefix("?") for name in kept if name.startswith("?ecdsa_brainpool") and "tls13" not in name]
    lines = [f"{number}.SignatureAlgorithms = {':'.join(names)}" for number, names in enumerate((known, in_3_2, kept), 1)]
    path = folder / f"without-{algorithm}.cnf"
    path.write_text(OPENSSL_CONFIG.format(line="\n".join(lines)))
    return path
