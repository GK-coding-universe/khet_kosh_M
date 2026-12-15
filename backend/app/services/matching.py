from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.residue import ResidueListing, ResidueType
from app.models.user import Industry
from app.services.pricing import calculate_transparent_pricing
from app.utils.geo import haversine_km

GRADE_RANK = {"basic": 1, "standard": 2, "premium": 3}


def find_marketplace_matches(
    db: Session,
    *,
    residue_type_id: Optional[int] = None,
    residue_category: Optional[str] = None,
    required_quantity_tonnes: float = 10.0,
    max_moisture_percent: Optional[float] = None,
    min_quality_grade: Optional[str] = None,
    max_price_per_tonne: Optional[float] = None,
    buyer_lat: Optional[float] = None,
    buyer_lon: Optional[float] = None,
    buyer_district: Optional[str] = None,
    industry: Optional[Industry] = None,
    max_distance_km: float = 600.0,
) -> dict[str, Any]:
    """
    Match available residue listings to an industry requirement, supporting both
    single-listing matches and collective multi-farmer clusters to reduce transport cost.
    Matches are proposals only — never auto-confirmed without verification & approval.
    """
    if industry:
        buyer_lat = buyer_lat if buyer_lat is not None else industry.latitude
        buyer_lon = buyer_lon if buyer_lon is not None else industry.longitude
        buyer_district = buyer_district or industry.district or industry.location

    query = db.query(ResidueListing).join(ResidueType, ResidueListing.residue_type_id == ResidueType.id).filter(
        ResidueListing.available_quantity > 0,
        ResidueListing.availability_status.in_(["available", "limited"]),
    )
    if residue_type_id:
        query = query.filter(ResidueListing.residue_type_id == residue_type_id)
    if residue_category:
        query = query.filter(ResidueType.category.ilike(residue_category.strip()))
    if max_moisture_percent is not None:
        query = query.filter(ResidueListing.moisture_percent <= max_moisture_percent)
    if max_price_per_tonne is not None and max_price_per_tonne > 0:
        query = query.filter(ResidueListing.estimated_price_per_tonne <= max_price_per_tonne)

    listings = query.all()
    min_rank = GRADE_RANK.get((min_quality_grade or "").lower(), 0)

    scored_candidates: list[dict[str, Any]] = []
    for lst in listings:
        if min_rank and GRADE_RANK.get(lst.quality_grade.lower(), 0) < min_rank:
            continue

        dist = haversine_km(buyer_lat, buyer_lon, lst.latitude, lst.longitude, fallback_km=50.0)
        if buyer_district and lst.district and buyer_district.lower() == lst.district.lower():
            dist = min(dist, 22.0)

        if dist > max_distance_km:
            continue

        alloc_qty = round(min(lst.available_quantity, required_quantity_tonnes), 4)
        pricing = calculate_transparent_pricing(
            base_price_per_tonne=lst.residue_type.base_price_per_tonne,
            quantity=alloc_qty,
            unit="tonnes",
            quality_grade=lst.quality_grade,
            moisture_percent=lst.moisture_percent,
            distance_km=dist,
        )

        # Transportation feasibility & match score (0-100)
        dist_score = max(0.0, 45.0 * (1.0 - dist / max(max_distance_km, 1.0)))
        qty_score = 30.0 * min(1.0, lst.available_quantity / max(required_quantity_tonnes, 1.0))
        verify_bonus = 15.0 if lst.verification_status == "verified" else 5.0
        moisture_bonus = 10.0 if (max_moisture_percent is None or lst.moisture_percent <= max_moisture_percent) else 0.0
        score = round(dist_score + qty_score + verify_bonus + moisture_bonus, 1)

        scored_candidates.append(
            {
                "listing_id": lst.id,
                "listing_code": lst.listing_code,
                "farmer_id": lst.farmer_id,
                "farmer_name": lst.farmer.full_name if lst.farmer else "Farmer",
                "village": lst.village,
                "district": lst.district,
                "state": lst.state,
                "residue_type_id": lst.residue_type_id,
                "residue_type_name": lst.residue_type.name,
                "available_quantity_tonnes": lst.available_quantity,
                "suggested_quantity_tonnes": alloc_qty,
                "moisture_percent": lst.moisture_percent,
                "quality_grade": lst.quality_grade,
                "verification_status": lst.verification_status,
                "distance_km": dist,
                "transport_feasible": dist <= max_distance_km,
                "price_per_tonne": pricing.effective_rate_per_tonne,
                "estimated_transport_cost": pricing.transport_cost,
                "service_commission": pricing.service_commission,
                "handling_charges": pricing.handling_charges,
                "gross_value": pricing.gross_value,
                "net_farmer_payout": pricing.net_farmer_payout,
                "match_score": score,
            }
        )

    scored_candidates.sort(key=lambda x: (-x["match_score"], x["distance_km"]))

    # Build collective multi-farmer clusters grouped by district + residue_type_id
    collective_clusters: list[dict[str, Any]] = []
    by_cluster: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for cand in scored_candidates:
        key = (cand["district"].lower(), cand["residue_type_id"])
        by_cluster.setdefault(key, []).append(cand)

    for (_dist_key, _rt_id), group in by_cluster.items():
        if len(group) < 2:
            # Also try combining across nearby candidates if same residue_type_id
            continue
        remaining = required_quantity_tonnes
        selected = []
        total_alloc = 0.0
        total_gross = 0.0
        for item in group:
            if remaining <= 0:
                break
            take = round(min(item["available_quantity_tonnes"], remaining), 4)
            if take <= 0:
                continue
            selected.append(
                {
                    "listing_id": item["listing_id"],
                    "listing_code": item["listing_code"],
                    "farmer_id": item["farmer_id"],
                    "farmer_name": item["farmer_name"],
                    "village": item["village"],
                    "allocated_quantity_tonnes": take,
                    "price_per_tonne": item["price_per_tonne"],
                }
            )
            total_alloc = round(total_alloc + take, 4)
            total_gross = round(total_gross + take * item["price_per_tonne"], 2)
            remaining = round(remaining - take, 4)

        if len(selected) >= 2 and total_alloc > 0:
            avg_dist = round(sum(g["distance_km"] for g in group[: len(selected)]) / len(selected), 2)
            # Collective pickup reduces transport cost by 20% via consolidated route
            pooled_pricing = calculate_transparent_pricing(
                base_price_per_tonne=total_gross / total_alloc,
                quantity=total_alloc,
                unit="tonnes",
                quality_grade="standard",
                distance_km=avg_dist,
            )
            discounted_transport = round(pooled_pricing.transport_cost * 0.80, 2)
            collective_clusters.append(
                {
                    "cluster_label": f"{group[0]['district']} Collective ({len(selected)} farmers)",
                    "residue_type_id": group[0]["residue_type_id"],
                    "residue_type_name": group[0]["residue_type_name"],
                    "district": group[0]["district"],
                    "farmer_count": len(selected),
                    "total_allocated_tonnes": total_alloc,
                    "fulfills_requirement": total_alloc >= required_quantity_tonnes,
                    "average_distance_km": avg_dist,
                    "estimated_gross_value": round(total_gross, 2),
                    "collective_transport_cost": discounted_transport,
                    "transport_savings_percent": 20,
                    "requires_verification_and_approval": True,
                    "participants": selected,
                }
            )

    # If no single-district collective existed, also try cross-district collective for same residue type
    if not collective_clusters and len(scored_candidates) >= 2:
        by_type: dict[int, list[dict[str, Any]]] = {}
        for cand in scored_candidates:
            by_type.setdefault(cand["residue_type_id"], []).append(cand)
        for _rt_id, group in by_type.items():
            if len(group) < 2:
                continue
            remaining = required_quantity_tonnes
            selected = []
            total_alloc = 0.0
            total_gross = 0.0
            for item in group:
                if remaining <= 0:
                    break
                take = round(min(item["available_quantity_tonnes"], remaining), 4)
                selected.append(
                    {
                        "listing_id": item["listing_id"],
                        "listing_code": item["listing_code"],
                        "farmer_id": item["farmer_id"],
                        "farmer_name": item["farmer_name"],
                        "village": item["village"],
                        "allocated_quantity_tonnes": take,
                        "price_per_tonne": item["price_per_tonne"],
                    }
                )
                total_alloc = round(total_alloc + take, 4)
                total_gross = round(total_gross + take * item["price_per_tonne"], 2)
                remaining = round(remaining - take, 4)
            if len(selected) >= 2 and total_alloc > 0:
                avg_dist = round(sum(g["distance_km"] for g in group[: len(selected)]) / len(selected), 2)
                pooled_pricing = calculate_transparent_pricing(
                    base_price_per_tonne=total_gross / total_alloc,
                    quantity=total_alloc,
                    unit="tonnes",
                    quality_grade="standard",
                    distance_km=avg_dist,
                )
                collective_clusters.append(
                    {
                        "cluster_label": f"Regional Collective ({len(selected)} farmers)",
                        "residue_type_id": group[0]["residue_type_id"],
                        "residue_type_name": group[0]["residue_type_name"],
                        "district": ", ".join(sorted({g["district"] for g in group[: len(selected)]})),
                        "farmer_count": len(selected),
                        "total_allocated_tonnes": total_alloc,
                        "fulfills_requirement": total_alloc >= required_quantity_tonnes,
                        "average_distance_km": avg_dist,
                        "estimated_gross_value": round(total_gross, 2),
                        "collective_transport_cost": round(pooled_pricing.transport_cost * 0.85, 2),
                        "transport_savings_percent": 15,
                        "requires_verification_and_approval": True,
                        "participants": selected,
                    }
                )

    return {
        "required_quantity_tonnes": required_quantity_tonnes,
        "requires_verification_and_approval": True,
        "single_matches": scored_candidates,
        "collective_matches": collective_clusters,
    }
