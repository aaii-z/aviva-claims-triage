from app.domain.models import Claim


def plain_claim(record: dict, **changes) -> Claim:
    """A claim with every priority indicator switched off, then the given changes applied.

    Keys use dotted paths, e.g. plain_claim(r, **{"customer.vulnerability_flag": True}).
    """
    base = {
        "customer.vulnerability_flag": False,
        "bodily_injury.present": False,
        "bodily_injury.medical_attention_sought": False,
        "third_party.injury_indicated": False,
        "third_party.represented": False,
        "vehicle.drivable": True,
        "vehicle.commercial_use": False,
        "damage.estimated_repair_cost_gbp": 1000,
    }
    for path, value in {**base, **changes}.items():
        target = record
        *parents, leaf = path.split(".")
        for key in parents:
            target = target[key]
        target[leaf] = value
    return Claim.model_validate(record)
