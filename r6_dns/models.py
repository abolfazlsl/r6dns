from dataclasses import dataclass, field


@dataclass
class ServerResult:
    name: str
    ip: str
    tags: list[str] = field(default_factory=list)
    rate: int = 0
    dns_avg_ms: float | None = None
    tcp_avg_ms: float | None = None
    resolve_failures: int = 0
    tcp_failures: int = 0
    block_hits: int = 0
    inconsistent_resolves: int = 0
    score: float | None = None
    notes: str = ""

    @property
    def tag_text(self) -> str:
        return ", ".join(self.tags) if self.tags else "-"

    def to_dict(self, rank: int | None = None) -> dict:
        payload = {
            "name": self.name,
            "ip": self.ip,
            "tags": self.tags,
            "rate": self.rate,
            "dns_avg_ms": self.dns_avg_ms,
            "tcp_avg_ms": self.tcp_avg_ms,
            "resolve_failures": self.resolve_failures,
            "tcp_failures": self.tcp_failures,
            "block_hits": self.block_hits,
            "inconsistent_resolves": self.inconsistent_resolves,
            "score": self.score,
            "notes": self.notes,
        }
        if rank is not None:
            payload["rank"] = rank
        return payload
