"""Evidence model: typed nodes, typed edges, evidence, and the status rules.

A claim's status is never typed in by hand. It is a pure function of the
evidence attached to the claim (see `decide_status`), so every status can be
re-derived and argued with.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from enum import Enum


class Status(str, Enum):
    VERIFIED = "independently_verified"
    SUPPORTED = "supported_by_available_evidence"
    PARTIAL = "partially_verified"
    INCONCLUSIVE = "inconclusive"
    CONTRADICTED = "contradicted"
    NOT_EVALUATED = "not_evaluated"


class Kind(str, Enum):
    CLAIM = "claim"
    ASSUMPTION = "assumption"
    METHOD = "method"
    DATASET = "dataset"
    CODE = "code"
    EXPERIMENT = "experiment"
    METRIC = "metric"
    RESULT = "result"
    CITATION = "citation"
    LIMITATION = "limitation"
    VERIFICATION = "verification"


class Rel(str, Enum):
    SUPPORTED_BY = "supported_by"        # claim -> experiment / result
    IMPLEMENTED_BY = "implemented_by"    # experiment -> code
    DERIVED_FROM = "derived_from"        # result -> dataset
    DEPENDS_ON = "depends_on"            # conclusion -> assumption
    CONTRADICTS = "contradicts"          # evidence -> claim
    REPRODUCES = "reproduces"            # verification -> result / claim
    THREATENS = "threatens"              # finding -> claim


class Direction(str, Enum):
    SUPPORTS = "supports"
    PARTIAL = "partially_supports"
    CONTRADICTS = "contradicts"
    THREATENS = "threatens"    # the number may be right; what it is said to mean is not
    NEUTRAL = "neutral"        # an attempt that could not decide (e.g. environment failure)


class Strength(str, Enum):
    """How the evidence was obtained, strongest first."""
    EXECUTED = "executed"            # code was run in this lab
    INTERNAL = "internal"            # the document's own numbers were recomputed
    SAVED_OUTPUT = "saved_output"    # matches an output the authors saved
    HEURISTIC = "heuristic"          # a pattern matched; a human should look


@dataclass
class Source:
    file: str
    line: int
    section: str = ""
    quote: str = ""
    file_sha256: str = ""

    def __str__(self):
        return f"{self.file}:{self.line}"


@dataclass
class Node:
    kind: Kind
    project: str
    text: str
    source: Source | None = None
    attrs: dict = field(default_factory=dict)
    id: str = ""

    def __post_init__(self):
        if not self.id:
            loc = f"{self.source.file}:{self.source.line}" if self.source else ""
            self.id = make_id(self.kind.value[:3], self.project, loc, self.text)


@dataclass
class Edge:
    src: str
    rel: Rel
    dst: str
    note: str = ""


@dataclass
class Evidence:
    claim_id: str
    direction: Direction
    strength: Strength
    summary: str
    data: dict = field(default_factory=dict)      # claimed / measured / tolerance ...
    provenance: dict = field(default_factory=dict)  # run id, command, file hashes
    id: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = make_id("ev", self.claim_id, self.strength.value, self.summary, str(self.data.get("claimed", "")))


@dataclass
class Finding:
    """A reviewer's or checker's observation. `certainty` is 'confirmed' only when
    a computation or an execution trace shows it; pattern matches are 'suspected'."""
    check: str
    message: str
    certainty: str = "suspected"      # suspected | confirmed
    basis: str = "heuristic"          # mechanical | heuristic
    severity: str = "medium"          # high | medium | low
    source: Source | None = None
    reviewer: str = ""
    action: str = ""
    evidence: dict = field(default_factory=dict)
    claim_id: str = ""

    def key(self):
        return (self.check, str(self.source))

    def to_dict(self):
        return asdict(self)


def make_id(prefix: str, *parts: str) -> str:
    return f"{prefix}-{hashlib.sha256('|'.join(parts).encode()).hexdigest()[:10]}"


def decide_status(evidence: list[Evidence]) -> tuple[Status, str]:
    """Derive a status and the rule that produced it.

    Heuristic evidence never moves a status: a pattern match is a reason to look,
    not a result. Missing evidence never yields CONTRADICTED.
    """
    D, S = Direction, Strength
    hard = [e for e in evidence if e.strength == S.EXECUTED]
    internal = [e for e in evidence if e.strength == S.INTERNAL]
    saved = [e for e in evidence if e.strength == S.SAVED_OUTPUT]

    against = [e for e in hard if e.direction == D.CONTRADICTS]
    full = [e for e in hard if e.direction == D.SUPPORTS]
    part = [e for e in hard if e.direction == D.PARTIAL]
    threat = [e for e in hard if e.direction == D.THREATENS]

    if against and (full or part):
        return Status.PARTIAL, "execution reproduced some parts and contradicted others"
    if against:
        return Status.CONTRADICTED, "an executed check disagrees with the claim"
    if any(e.direction == D.CONTRADICTS for e in internal) and not full:
        return Status.CONTRADICTED, "the document's own numbers disagree with the claim"
    if full and threat:
        return Status.PARTIAL, "the number reproduces, but an executed check undermines what it is taken to mean"
    if full:
        return Status.VERIFIED, "reproduced by execution in this lab"
    if part:
        return Status.PARTIAL, "execution reproduced the claim only approximately or in part"
    if threat:
        return Status.INCONCLUSIVE, "an executed check raises a validity threat; the number itself was not tested"
    if any(e.direction == D.CONTRADICTS for e in saved):
        return Status.CONTRADICTED, "the authors' own saved output disagrees with the claim"
    if any(e.direction == D.SUPPORTS for e in saved + internal):
        return Status.SUPPORTED, "consistent with the authors' saved output or own arithmetic; not re-run"
    if hard:
        return Status.INCONCLUSIVE, "verification was attempted and could not decide"
    return Status.NOT_EVALUATED, "no check has been run"
