from pydantic import BaseModel, field_validator
from typing import Optional
from enum import Enum


class TopologyType(str, Enum):
    ring = "ring"
    mesh = "mesh"
    spine_leaf = "spine_leaf"


class Vendor(str, Enum):
    arista = "arista"
    cisco_iosxe = "cisco_iosxe"
    cisco_nxos = "cisco_nxos"


class Protocol(str, Enum):
    ospf = "ospf"
    ibgp = "ibgp"
    ebgp = "ebgp"


class NetworkIntent(BaseModel):
    topology_type: TopologyType
    router_count: int
    vendor: Vendor
    protocol: Protocol
    custom_names: Optional[list[str]] = None
    custom_asns: Optional[list[int]] = None

    @field_validator("router_count")
    @classmethod
    def router_count_positive(cls, v: int) -> int:
        if v < 2:
            raise ValueError("router_count must be at least 2")
        return v

    @field_validator("custom_names")
    @classmethod
    def names_match_count(cls, v: Optional[list[str]], info) -> Optional[list[str]]:
        if v is not None and "router_count" in info.data:
            if len(v) != info.data["router_count"]:
                raise ValueError("custom_names length must match router_count")
        return v

    @field_validator("custom_asns")
    @classmethod
    def asns_match_count(cls, v: Optional[list[int]], info) -> Optional[list[int]]:
        if v is not None and "router_count" in info.data:
            if len(v) != info.data["router_count"]:
                raise ValueError("custom_asns length must match router_count")
        return v
