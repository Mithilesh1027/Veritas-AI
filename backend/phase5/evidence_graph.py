"""1. Evidence graph: claims, evidence and sources as nodes; stance/citation/copy as edges."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Iterable, List, Optional, Set

from .models import Claim, Evidence, Source, Stance


class Relation(str, Enum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    MENTIONS = "mentions"
    PUBLISHED_BY = "published_by"
    CITES = "cites"
    COPIES = "copies"  # copy -> original


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    relation: Relation


def claim_node(i: str) -> str: return f"claim:{i}"
def evidence_node(i: str) -> str: return f"evidence:{i}"
def source_node(i: str) -> str: return f"source:{i}"


def _strip(node: str) -> str:
    return node.split(":", 1)[1]


class EvidenceGraph:
    def __init__(self) -> None:
        self._nodes: Dict[str, dict] = {}
        self._out: Dict[str, List[Edge]] = defaultdict(list)
        self._in: Dict[str, List[Edge]] = defaultdict(list)
        self._pending: List[tuple] = []  # (evidence_node, cited_id) not yet resolvable

    # -- construction -------------------------------------------------
    def add_node(self, node_id: str, kind: str, **attrs) -> None:
        cur = self._nodes.get(node_id)
        if cur is None:
            self._nodes[node_id] = {"kind": kind, **attrs}
        else:
            if cur["kind"] == "unknown":
                cur["kind"] = kind
            cur.update(attrs)

    def add_edge(self, src: str, dst: str, relation: Relation) -> bool:
        for n in (src, dst):
            if n not in self._nodes:
                self.add_node(n, "unknown")
        edge = Edge(src, dst, relation)
        if edge in self._out[src]:
            return False
        self._out[src].append(edge)
        self._in[dst].append(edge)
        return True

    def add_claim(self, claim: Claim) -> None:
        self.add_node(claim_node(claim.id), "claim", text=claim.text)

    def add_source(self, source: Source) -> None:
        self.add_node(source_node(source.id), "source", domain=source.domain,
                      owner=source.owner, source_kind=source.kind)

    def add_evidence(self, ev: Evidence) -> None:
        en = evidence_node(ev.id)
        self.add_node(en, "evidence", stance=ev.stance.value, claim_id=ev.claim_id,
                      source_id=ev.source_id, published_at=ev.published_at)
        rel = {Stance.SUPPORTS: Relation.SUPPORTS, Stance.REFUTES: Relation.REFUTES}.get(
            ev.stance, Relation.MENTIONS)
        self.add_edge(en, claim_node(ev.claim_id), rel)
        self.add_edge(en, source_node(ev.source_id), Relation.PUBLISHED_BY)
        for c in ev.cites:
            self._pending.append((en, c))
        self._resolve_pending()

    def add_copy(self, copy_evidence_id: str, original_evidence_id: str) -> bool:
        return self.add_edge(evidence_node(copy_evidence_id), evidence_node(original_evidence_id),
                             Relation.COPIES)

    def _resolve_pending(self) -> None:
        still = []
        for en, c in self._pending:
            if self._nodes.get(evidence_node(c), {}).get("kind") == "evidence":
                self.add_edge(en, evidence_node(c), Relation.CITES)
            elif source_node(c) in self._nodes:
                self.add_edge(en, source_node(c), Relation.CITES)
            else:
                still.append((en, c))
        self._pending = still

    # -- queries ------------------------------------------------------
    def node(self, node_id: str) -> Optional[dict]:
        return self._nodes.get(node_id)

    def edges(self, relation: Optional[Relation] = None) -> List[Edge]:
        return [e for es in self._out.values() for e in es if relation in (None, e.relation)]

    def successors(self, node_id: str, relation: Optional[Relation] = None) -> List[str]:
        return [e.dst for e in self._out.get(node_id, []) if relation in (None, e.relation)]

    def predecessors(self, node_id: str, relation: Optional[Relation] = None) -> List[str]:
        return [e.src for e in self._in.get(node_id, []) if relation in (None, e.relation)]

    def evidence_for(self, claim_id: str, stance: Optional[Stance] = None) -> List[str]:
        wanted = {Stance.SUPPORTS: Relation.SUPPORTS, Stance.REFUTES: Relation.REFUTES,
                  Stance.NEUTRAL: Relation.MENTIONS}
        out = []
        for e in self._in.get(claim_node(claim_id), []):
            if stance is None or e.relation == wanted[stance]:
                out.append(_strip(e.src))
        return out

    def source_of(self, evidence_id: str) -> Optional[str]:
        s = self.successors(evidence_node(evidence_id), Relation.PUBLISHED_BY)
        return _strip(s[0]) if s else None

    def origins(self, node_id: str) -> Set[str]:
        """Terminal nodes reached by following COPIES/CITES edges (cycle safe)."""
        follow = {Relation.COPIES, Relation.CITES}
        seen: Set[str] = set()
        roots: Set[str] = set()
        stack = [node_id]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            nxt = [e.dst for e in self._out.get(n, []) if e.relation in follow]
            if nxt:
                stack.extend(nxt)
            else:
                roots.add(n)
        return roots

    def origin_sources(self, claim_id: str) -> Set[str]:
        """Distinct original sources behind all evidence for a claim."""
        result: Set[str] = set()
        for eid in self.evidence_for(claim_id):
            for root in self.origins(evidence_node(eid)):
                if root.startswith("evidence:"):
                    src = self.source_of(_strip(root))
                    if src:
                        result.add(src)
                elif root.startswith("source:"):
                    result.add(_strip(root))
        return result

    def components(self) -> List[Set[str]]:
        adj: Dict[str, Set[str]] = defaultdict(set)
        for e in self.edges():
            adj[e.src].add(e.dst)
            adj[e.dst].add(e.src)
        seen: Set[str] = set()
        comps = []
        for n in self._nodes:
            if n in seen:
                continue
            comp, stack = set(), [n]
            while stack:
                x = stack.pop()
                if x in comp:
                    continue
                comp.add(x)
                stack.extend(adj[x] - comp)
            seen |= comp
            comps.append(comp)
        return comps

    def to_dict(self) -> dict:
        return {
            "nodes": [{"id": k, **{a: (str(v) if hasattr(v, "isoformat") else v) for a, v in d.items()}}
                      for k, d in self._nodes.items()],
            "edges": [{"src": e.src, "dst": e.dst, "relation": e.relation.value} for e in self.edges()],
        }
