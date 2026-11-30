from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Leg:
    origin: str
    destination: str
    depart: str          # ISO "YYYY-MM-DDTHH:MM"
    arrive: str | None = None
    carrier: str = ""
    flight_no: str = ""


@dataclass
class Offer:
    source: str                     # ryanair | google | travelpayouts | rainbow | przesiadka
    origin: str
    destination: str
    price: float
    depart: str                     # data/godzina wylotu (ISO)
    return_date: str | None = None  # data powrotu (dla lotów w obie strony)
    currency: str = "PLN"
    dest_name: str = ""
    dest_country: str = ""
    stops: int = 0
    airlines: list[str] = field(default_factory=list)
    legs: list[Leg] = field(default_factory=list)
    url: str = ""
    note: str = ""
    # wypełniane przez scoring
    level: str = ""                 # "" | "dobra" | "super"
    reasons: list[str] = field(default_factory=list)
    distance_km: int | None = None

    @property
    def is_return(self) -> bool:
        return bool(self.return_date)

    @property
    def kind(self) -> str:
        return "rt" if self.is_return else "ow"

    @property
    def route_key(self) -> str:
        return f"{self.origin}-{self.destination}-{self.kind}"

    @property
    def alert_key(self) -> str:
        return f"{self.route_key}-{self.depart[:10]}-{(self.return_date or '')[:10]}"

    @property
    def price_per_direction(self) -> float:
        return self.price / 2 if self.is_return else self.price

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Offer:
        d = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        d["legs"] = [Leg(**leg) for leg in d.get("legs", [])]
        return cls(**d)
